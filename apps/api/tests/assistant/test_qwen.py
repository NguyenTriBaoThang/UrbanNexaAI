import datetime as dt
import json

import httpx
import pytest
from cryptography.fernet import Fernet

from app.adapters.llm.provider import LLMProviderError, QWEN_MODEL
from app.api.dependencies import get_llm_provider
from app.core.config import settings
from app.models.insight_entities import PlaceInsight
from app.models.trip_entities import TripDestination, TripPlace
from app.services.assistant import llm, pipeline, qwen
from app.services.assistant.brief import from_tool
from app.services.assistant.pool import load
from app.services.trip.domain import Itinerary
from app.services.trip.replan import to_draft
from app.services.trip import llm as trip_llm
from tests.assistant.conftest import events_of
from tests.test_integrations import _admin_session


def _select(client, db, monkeypatch):
    monkeypatch.setattr(settings, "integration_secrets_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "assistant_model", "gemini-test")
    monkeypatch.setattr(settings, "assistant_fallback_model", "gemini-spare")
    _admin_session(client, db)
    for values in [{"provider": "gemini", "gemini_api_key": "test-secret"}, {"provider": "qwen"}]:
        response = client.put("/api/admin/integrations/ai", json={"values": values})
        assert response.status_code == 200 and "test-secret" not in response.text
    ai = next(group for group in response.json() if group["service"] == "ai")
    assert ai["active_provider"] == "qwen" and ai["relevant_fields"] == [] and not ai["missing"]


def test_admin_switch_to_local_and_back_preserves_gemini(client, db_session, monkeypatch):
    _select(client, db_session, monkeypatch)
    local = get_llm_provider(db_session)
    assert local.local_qwen and local.model_name == QWEN_MODEL
    assert local.base_url == "http://127.0.0.1:11435/v1"
    assert client.get("/api/chat/status").json()["assistant_mode"] == "qwen_compatible"
    model = llm.connect(db_session)
    assert model.local_qwen and model.name == QWEN_MODEL and not model.fallback
    assert model.client.max_retries == 0
    assert model.client.with_options(timeout=15).base_url == model.client.base_url
    assert not model.client._client.trust_env and not model.client._client.follow_redirects
    with pytest.raises(LLMProviderError, match="only accepts text"):
        local.generate("", {}, {}, [("image/png", b"not an image")])
    assert trip_llm.embed(db_session, ["local query"]) is None
    assert client.put("/api/admin/integrations/ai", json={"values": {"qwen_base_url": "https://example.org"}}).status_code == 422
    assert client.put("/api/admin/integrations/ai", json={"values": {"provider": "gemini"}}).status_code == 200
    assert get_llm_provider(db_session).api_key == "test-secret"
    assert llm.connect(db_session).fallback == "gemini-spare"


def _local(monkeypatch, answers):
    calls = []

    def local_send(self, request):
        assert request.url.host == "127.0.0.1" and request.url.path == "/v1/chat/completions"
        assert "test-secret" not in str(request.headers)
        body = json.loads(request.content)
        calls.append(body)
        assert body["model"] == QWEN_MODEL
        if not answers:
            raise httpx.ConnectError("offline", request=request)
        content = json.dumps(answers.pop(0))
        return httpx.Response(200, request=request, json={
            "id": "test", "model": QWEN_MODEL, "created": 1, "object": "chat.completion",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14},
        })

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", local_send)
    return calls


def test_local_sse_preserves_group_budget_and_only_uses_offered_places(client, pool, monkeypatch):
    _select(client, pool, monkeypatch)
    client.cookies.clear()
    reading = {"action": "plan", "language": "vi", "period": "day", "roles": ["ca_phe", "bao_tang"]}
    calls = _local(monkeypatch, [reading])
    response = client.post("/api/assistant/messages", json={"message": "Sài Gòn 2 ngày, 3 triệu, 2 người, thích cafe và lịch sử"})
    events = events_of(response)
    brief = next(event["brief"] for event in events if event["type"] == "understood")
    assert (brief["travelers"], brief["days"], brief["budget_vnd"]) == (2, 2, 3_000_000)
    options = next(event for event in events if event["type"] == "options")
    assert len(calls) == 1 and not options["vetted"]  # no negative preference, no speculative vetting
    for option in options["options"]:
        assert len(option["itinerary"]["days"]) == 2
        assert option["itinerary"]["total_cost"] < brief["budget_vnd"]
    body = {"message": "Thêm 1 người", "brief": option["brief"],
            "draft": to_draft(Itinerary.model_validate(option["itinerary"])).model_dump(mode="json")}
    confirmed = events_of(client.post("/api/assistant/messages", json=body))
    assert confirmed[-2]["type"] == "confirm_replan" and confirmed[-2]["changes"] == {"travelers": 3}
    replanned = events_of(client.post("/api/assistant/messages", json={**body, "action": "replan"}))
    updated = next(event["brief"] for event in replanned if event["type"] == "understood")
    assert updated["travelers"] == 3 and updated["budget_vnd"] == 3_000_000
    assert updated["days"] == 2 and updated["plans"] == option["brief"]["plans"]
    options = next(event for event in replanned if event["type"] == "options")
    assert all(item["itinerary"]["total_cost"] < updated["budget_vnd"] for item in options["options"])
    assert len(calls) == 1 and calls[0]["response_format"]["type"] == "json_schema"


def test_per_person_budget_and_invalid_reading(client, pool, monkeypatch):
    _select(client, pool, monkeypatch)
    reading = {"action": "plan", "language": "vi", "period": "day", "roles": ["ca_phe"]}
    _local(monkeypatch, [reading, {"action": "invent_place"}])
    now = pipeline.dt.datetime.now(pipeline.LOCAL_TZ)
    message = "2 ngày, 2 người, 500k mỗi người, cà phê"
    model = llm.connect(pool)
    tool, args = qwen.read(model, [], message, now, None, False)
    brief = from_tool(args, message, now)
    assert tool == "lap_lich" and brief.budget_vnd == 1_000_000
    assert qwen.numeric_edit(brief, "700k mỗi người", now).budget_vnd == 1_400_000
    assert qwen.numeric_edit(brief, "Thêm 1 người, về trước 17 giờ", now) is None
    with pytest.raises(llm.AssistantError, match="chưa đọc được"):
        qwen.read(model, [], message, now, None, False)


def test_only_explicit_exclusions_can_trigger_a_veto(client, pool, monkeypatch):
    _select(client, pool, monkeypatch)
    client.cookies.clear()
    reading = {"action": "plan", "language": "vi", "period": "evening", "roles": ["ca_phe"]}
    calls = _local(monkeypatch, [reading, {"reject": [-1, 9999]}])
    events = events_of(client.post("/api/assistant/messages", json={"message": "Tối mai lên lịch cà phê, không nhậu"}))
    options = next(event for event in events if event["type"] == "options")
    assert options["vetted"] and len(calls) == 2
    assert all(p["kind"] == "cafe" for o in options["options"] for p in o["places"].values())


def test_qwen_down_no_remote_fallback(client, pool, monkeypatch):
    _select(client, pool, monkeypatch)
    calls = _local(monkeypatch, [])
    check = client.post("/api/admin/integrations/ai/test")
    assert not check.json()["ok"] and "start-qwen.ps1" in check.json()["detail_vi"]
    client.cookies.clear()
    events = events_of(client.post("/api/assistant/messages", json={"message": "Sài Gòn 2 ngày"}))
    assert events[-2]["code"] == "ai_down" and len(calls) == 2


def test_development_catalog_is_opt_in_and_does_not_revive_withdrawn_places(db_session, sample_experience, monkeypatch):
    poi = sample_experience.poi
    poi.verification_status = "verified"
    poi.catalog_status = "published"
    poi.district = "Quận 1, TP.HCM"
    db_session.add(TripDestination(slug="tp-hcm", name="TP.HCM", lat=10.77, lon=106.7, hubs={}))
    db_session.flush()
    place = TripPlace(ext_id="sai-gon-test", destination="tp-hcm", name=poi.name, lat=poi.latitude, lon=poi.longitude,
                      source="https://example.org", price=55000, open_hours={"mon": ["07:00", "19:00"]}, kind="cafe")
    db_session.add(place)
    db_session.flush()
    monday = dt.date(2026, 12, 28)
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "assistant_local_catalog", False)
    assert not load(db_session, [monday])
    monkeypatch.setattr(settings, "assistant_local_catalog", True)
    spot, = load(db_session, [monday])
    assert spot.price.per_person_vnd == 55000 and spot.trust == "recheck"
    assert spot.hours[monday] == ([(420, 1140)], False)
    assert not load(db_session, [monday + dt.timedelta(days=1)])
    monkeypatch.setattr(settings, "app_env", "production")
    assert not load(db_session, [monday])
    monkeypatch.setattr(settings, "app_env", "development")
    place.price = 0
    db_session.flush()
    assert not load(db_session, [monday])
    place.price = 55000
    poi.catalog_status = "hidden"
    db_session.flush()
    assert not load(db_session, [monday])
    poi.catalog_status = "published"
    db_session.add(PlaceInsight(poi_id=poi.id, source_key="withdrawn", area="q1", people_count=1, active=False,
                                generated_at=dt.datetime.now(dt.timezone.utc)))
    db_session.flush()
    assert not load(db_session, [monday])
