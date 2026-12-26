"""The acceptance command must notice the plans it is meant to refuse."""

import json
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from app.core.config import settings
from app.models.entities import Evidence
from app.services.evidence_service import REQUIRED_FIELDS
from app.services.m5 import verifier
from scripts import check_taste_planner
from scripts.check_taste_planner import SAMPLES, check_real_routes, failures, next_saturday, run, summary
from tests.test_place_insights import community_poi, verified_poi  # noqa: F401  (fixtures)


def _open_all_day(db_session, *pois):
    for poi in pois:
        poi.structured_hours = {"days": {day: [{"open": "06:00", "close": "23:30"}] for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}}
    db_session.commit()


def test_twelve_samples_on_the_next_saturday():
    assert len(SAMPLES) == 12
    assert next_saturday(date(2026, 12, 25)) == date(2026, 12, 26)
    assert next_saturday(date(2026, 12, 26)) == date(2027, 1, 2)  # a Saturday means the one after it


def test_too_few_plans_and_a_missing_reason_are_refused(db_session):
    results = run(db_session, next_saturday(date.today()))
    assert any("0/12" in line for line in failures(db_session, results))
    assert not any("thiếu lý do" in line for line in failures(db_session, results))  # an empty catalog says why
    silent = results["trời mưa"].model_copy(update={"fewer_than_five_reason": None, "infeasibility_reasons": []})
    assert "trời mưa: không có phương án mà thiếu lý do" in failures(db_session, results | {"trời mưa": silent})


def test_same_first_plan_for_a_couple_and_a_group_is_refused(db_session, community_poi):
    _open_all_day(db_session, community_poi)
    results = run(db_session, next_saturday(date.today()))
    assert results["cặp đôi"].plans[0].stops[0].poi_id == results["nhóm bạn"].plans[0].stops[0].poi_id
    assert any("cặp đôi và nhóm bạn" in line for line in failures(db_session, results))


@pytest.mark.parametrize("empty", [("cặp đôi",), ("nhóm bạn",), ("cặp đôi", "nhóm bạn")])
def test_a_couple_and_a_group_that_cannot_be_compared_are_refused(db_session, community_poi, empty):
    _open_all_day(db_session, community_poi)
    results = run(db_session, next_saturday(date.today()))
    results |= {name: results[name].model_copy(update={"plans": [], "fewer_than_five_reason": "hết chỗ"}) for name in empty}
    line = f"không so được cặp đôi với nhóm bạn: {', '.join(empty)} không có phương án"
    assert line in failures(db_session, results)


def test_a_price_without_basis_and_trust_without_source_are_refused(db_session, verified_poi):
    _open_all_day(db_session, verified_poi)
    results = run(db_session, next_saturday(date.today()))
    stop = results["không chọn gu"].plans[0].stops[0]
    assert (stop.cost_basis, stop.cost_vnd, stop.trust) == ("unknown", None, "recheck")
    assert not any("chưa rõ giá" in line or "không có nguồn" in line for line in failures(db_session, results))

    stop.cost_vnd, stop.trust = 0, "verified"
    found = failures(db_session, results)
    assert any("chưa rõ giá mà vẫn có số tiền 0" in line for line in found)
    assert any("ghi đã xác minh mà không có nguồn còn hạn" in line for line in found)
    assert "1 điểm" in summary(results) and "REAL_DATA_ONLY tắt" in summary(results)

    now = datetime.now(timezone.utc)
    source = Evidence(
        id="ev-check", source_uri="https://example.com", source_type="official", target_type="poi", target_id=verified_poi.id,
        target_revision=verified_poi.data_revision, verification_status="verified", fields_covered=["name"],
        observed_at=now - timedelta(days=1), expires_at=now + timedelta(days=1),
    )
    db_session.add(source)
    db_session.commit()
    assert any("không có nguồn" in line for line in failures(db_session, results))  # a source for the name alone proves too little
    source.fields_covered = sorted(REQUIRED_FIELDS["poi"])
    db_session.commit()
    assert not any("không có nguồn" in line for line in failures(db_session, results))
    source.expires_at = now - timedelta(minutes=1)
    db_session.commit()
    assert any("không có nguồn" in line for line in failures(db_session, results))


def test_no_route_is_asked_without_the_flag(db_session, community_poi, monkeypatch):
    asked = []
    monkeypatch.setattr(verifier, "resolve_detailed_route", lambda *args, **kwargs: asked.append(args))
    _open_all_day(db_session, community_poi)
    assert any(result.plans for result in run(db_session, next_saturday(date.today())).values())
    assert asked == []


@pytest.fixture
def stub_service(monkeypatch):
    """The Goong adapter with its network replaced: `answer` gets every request that would have left."""
    left = []

    def send(self, request):
        left.append(request)
        return send.answer(request)

    send.answer = None
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", send)
    for name, value in {
        "app_env": "development", "routing_provider": "goong", "goong_api_key": "stub", "routing_retry_max_attempts": 2,
        "goong_api_base_url": "https://routes.invalid",
    }.items():
        monkeypatch.setattr(settings, name, value)
    return send, left


def _time_out(request):
    raise httpx.ReadTimeout("stub", request=request)


def _route(request):
    leg = {"distance": {"value": 900}, "duration": {"value": 240}}
    return httpx.Response(200, content=json.dumps({"status": "OK", "routes": [{"legs": [leg]}]}).encode(), request=request)


def test_real_routes_counts_the_retry_after_a_timeout(db_session, community_poi, stub_service, capsys):
    send, left = stub_service
    send.answer = _time_out
    _open_all_day(db_session, community_poi)
    found = check_real_routes(db_session, next_saturday(date.today()))
    assert len(left) == 2  # one place on the route is asked, then asked again
    assert "2 lượt gửi tới dịch vụ, 0 lượt lấy từ bộ nhớ đệm" in capsys.readouterr().out
    assert "không chặng nào có đường thật" in found


def test_real_routes_never_sends_more_than_the_limit(db_session, community_poi, stub_service, monkeypatch, capsys):
    send, left = stub_service
    send.answer = _time_out
    monkeypatch.setattr(check_taste_planner, "MAX_REQUESTS", 1)
    _open_all_day(db_session, community_poi)
    found = check_real_routes(db_session, next_saturday(date.today()))
    assert len(left) == 1
    assert "1 lượt gửi tới dịch vụ" in capsys.readouterr().out
    assert any("đã chặn 1 lượt" in line for line in found)


def test_real_routes_tells_cache_hits_from_requests(db_session, community_poi, stub_service, capsys):
    send, left = stub_service
    send.answer = _route
    _open_all_day(db_session, community_poi)
    day = next_saturday(date.today())
    assert check_real_routes(db_session, day) == []
    sent = len(left)
    assert sent and f"{sent} lượt gửi tới dịch vụ, 0 lượt lấy từ bộ nhớ đệm" in capsys.readouterr().out
    assert "không lượt nào tới dịch vụ, chưa đo được" in check_real_routes(db_session, day)
    assert len(left) == sent
    assert f"0 lượt gửi tới dịch vụ, {sent} lượt lấy từ bộ nhớ đệm" in capsys.readouterr().out


def test_real_routes_fails_when_one_leg_has_no_real_route(db_session, community_poi, stub_service, monkeypatch):
    send, left = stub_service
    monkeypatch.setattr(settings, "routing_retry_max_attempts", 1)
    send.answer = lambda request: _route(request) if len(left) == 1 else _time_out(request)
    _open_all_day(db_session, community_poi)
    assert check_real_routes(db_session, next_saturday(date.today())) == ["chỉ 1/2 chặng có đường thật"]
