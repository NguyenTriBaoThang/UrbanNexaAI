import datetime as dt
import functools
import json
import math

import pytest

from app.models.trip_entities import TripDestination
from app.schemas.place_insights import InsightBundle
from app.services.assistant import llm, pipeline
from app.services.trip import distance
from app.core.config import settings
from scripts.import_insights import import_bundle
from tests.trip.conftest import FakeClient, reply

# (name, roles, labels, OSM hours). Laid out on a tight grid in one district, so that any two are a short ride apart.
PLACES = [
    ("Phở Sớm Mai", ["an_sang"], {"gu:an_uong": "ke", "tien:binh_dan": "ke"}, "Mo-Su 06:00-11:00"),
    ("Bánh Cuốn Đầu Ngõ", ["an_sang"], {"gu:an_uong": "ke"}, None),
    ("Hủ Tiếu Bến Cũ", ["an_sang", "an_trua"], {"tien:binh_dan": "ke"}, None),
    ("Cơm Nhà Vườn", ["an_trua"], {"tien:vua": "ke"}, "Mo-Su 10:00-21:00"),
    ("Bếp Chay An Nhiên", ["an_trua", "an_toi"], {"an:chay": "ke", "tien:binh_dan": "ke"}, "Mo-Su 10:00-21:30"),
    ("Đậu Hũ Lá Sen", ["an_toi", "an_trua"], {"an:chay": "ke"}, None),
    ("Quán Bến Nghé", ["an_toi"], {"kk:yen_tinh": "ke", "ai:cap_doi": "ke", "tien:vua": "ke"}, None),
    ("Nhà Hàng Lầu Cao", ["an_toi"], {"tien:thoai_mai": "ke"}, None),
    ("Cà Phê Hiên Vắng", ["ca_phe"], {"kk:yen_tinh": "ke", "gu:ca_phe": "ke", "ai:cap_doi": "ke"}, "Mo-Su 07:00-22:30"),
    ("Cà Phê Ngã Tư", ["ca_phe"], {"gu:ca_phe": "ke", "ngai:on": "ke"}, None),
    ("Trà Gốc Me", ["ca_phe"], {"kk:yen_tinh": "suy"}, None),
    ("Bảo Tàng Phố Xưa", ["bao_tang"], {"gu:lich_su": "ke"}, "Tu-Su 08:00-17:00"),
    ("Nhà Trưng Bày Gốm", ["bao_tang", "trien_lam"], {"gu:lich_su": "ke", "gu:nghe_thuat": "ke"}, None),
    ("Chùa Lá Bồ Đề", ["tam_linh"], {"gu:tam_linh": "ke"}, None),
    ("Bến Tàu Ngắm Sông", ["tham_quan"], {"gu:chup_anh": "ke", "gu:thien_nhien": "ke"}, None),
    ("Công Viên Cây Dầu", ["cong_vien"], {"gu:thien_nhien": "ke"}, None),
    ("Chè Bà Tám", ["an_vat"], {"gu:an_uong": "ke"}, None),
    ("Chợ Đêm Cầu Mống", ["cho", "an_vat"], {"gu:mua_sam": "ke"}, None),
    ("Bar Mái Tôn", ["bar"], {"gu:bar_nhac": "ke"}, None),
    ("Lớp Nặn Gốm Chiều", ["vui_choi"], {"gu:vui_choi": "ke", "ai:cap_doi": "ke"}, None),
]


def bundle(places=PLACES) -> InsightBundle:
    step = math.degrees(280 / 6_371_008.8)
    points = [{
        "key": f"k_{n}", "name": name, "lat": 10.770 + step * (n // 5), "lng": 106.690 + step * (n % 5), "address": None,
        "position": {"source": "osm", "ref": f"node/{n + 1}", "license": "ODbL-1.0"}, "area": "q1", "roles": roles, "labels": labels,
        "summary": f"Khách kể về {name}.", "tips": [], "cautions": [], "people_count": 3 + n % 4, "latest_month": "2026-11", "hours_osm": hours,
        "diet_note": "Hỏi lại quán trước khi gọi món." if "an:chay" in labels else None, "keywords": ["gốm"] if "Gốm" in name else [],
    } for n, (name, roles, labels, hours) in enumerate(places)]
    return InsightBundle.model_validate({"format": "saigon-insights-v1", "generated_at": "2026-12-28T10:00:00+07:00", "points": points})


@pytest.fixture
def pool(db_session, monkeypatch):
    """The catalog the assistant plans from. The road network and the forecast stay offline."""
    distance._cache.clear()
    monkeypatch.setattr(settings, "goong_api_key", "")
    monkeypatch.setattr(pipeline, "weather_for", lambda trip: None)
    morning = dt.datetime.now(pipeline.LOCAL_TZ).replace(hour=7, minute=0)  # late in the day, "today" has fewer places left to offer
    monkeypatch.setattr(pipeline, "Turn", functools.partial(pipeline.Turn, now=morning))
    db_session.add(TripDestination(slug="tp-hcm", name="TP. Hồ Chí Minh", lat=10.7769, lon=106.7009, hubs={}))
    import_bundle(db_session, bundle())
    db_session.commit()
    return db_session


@pytest.fixture
def ai(monkeypatch):
    """Set the model's answers in order; a function answers from the request it was sent."""
    class Scripted(FakeClient):
        def _create(self, **request):
            self.calls.append(request)
            answer = self.responses.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer(request) if callable(answer) else answer

    def use(*answers):
        client = Scripted(answers)
        monkeypatch.setattr(llm, "chat_client", lambda db: (client, "gemini-3.5-flash-lite"))
        return client
    return use


def keep_all(request):
    """A vetter that strikes nothing out."""
    return verdict(request, lambda name: True)


def verdict(request, wanted):
    rows, code = [], None
    for line in request["messages"][1]["content"].splitlines():
        if line[:1] in "ABCDE" and line[1:2].isdigit():
            rows.append({"ma": line.split(" ")[0], "giu": []})
        elif line.startswith("  ") and rows and wanted(line.split(". ", 1)[1].split(" | ")[0]):
            rows[-1]["giu"].append(int(line.split(".")[0]))
    return reply(("duyet_cho", {"chang": rows}))


def events_of(response) -> list[dict]:
    assert response.status_code == 200, response.text
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
