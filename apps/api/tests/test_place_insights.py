from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from geoalchemy2.elements import WKTElement
from sqlalchemy import event, select

from app.core.config import settings
from app.core.enums import VerificationStatus
from app.models.entities import POI, POIAlias, POIEntrance, SiteCollection
from app.models.insight_entities import PlaceInsight
from app.repositories.experience_repository import ExperienceRepository
from app.schemas.m3_chat import M3RetrievalSearchRequest
from app.schemas.m5_planner import StructuredTripRequest
from app.schemas.routing import RouteEndpoint
from app.services.chat_response_service import _catalog_context
from app.services.m3.orchestrator import _load_poi_aliases
from app.services.m3.retrieval import search_unified_pois
from app.services.m5.candidates import generate_m5_candidates
from app.services.place_insights import (
    DIET_LABELS, LABELS, in_public_geo_catalog, schedulable, visible_poi_statuses,
)
from app.services.routing_entrances import select_entrance_for_poi
from app.services.routing_service import _coordinates
from tests.conftest import add_slot
from tests.helpers import bearer_for, make_user


def _poi(db_session, name: str, status: str) -> POI:
    poi = POI(
        name=name, description="Quán nhỏ", district="District 1", latitude=10.775, longitude=106.7,
        geom=WKTElement("POINT(106.7 10.775)", srid=4326), category="food", address="Địa chỉ thử",
        verification_status=status,
    )
    db_session.add(poi)
    db_session.commit()
    return poi


@pytest.fixture
def community_poi(db_session) -> POI:
    poi = _poi(db_session, "Quán Chè Hẻm Nhỏ", VerificationStatus.COMMUNITY.value)
    db_session.add(PlaceInsight(
        poi_id=poi.id, source_key="test:che-hem-nho", area="govap", roles=["tam_linh"], labels={"ai:mot_minh": "ke"},
        summary="Chè ngon.", tips=[], cautions=[], people_count=2, latest_month="2026-11",
        position={"source": "osm", "ref": "node/1", "license": "ODbL-1.0"},
        generated_at=datetime.now(timezone.utc), active=True, created_poi=True,
    ))
    db_session.commit()
    return poi


@pytest.fixture
def verified_poi(db_session) -> POI:
    return _poi(db_session, "Điểm đã xác minh", "verified")


@pytest.fixture
def community_experience(db_session, community_poi, sample_experience):
    sample_experience.poi = community_poi
    sample_experience.verification_status = "verified"
    db_session.commit()
    return sample_experience


def m5_request(near: POI) -> StructuredTripRequest:
    point = {"latitude": near.latitude, "longitude": near.longitude, "label": "Gốc"}
    return StructuredTripRequest(
        origin=point, destination=point, start_at="2030-10-01T08:00:00+07:00", end_at="2030-10-01T15:00:00+07:00",
        group_size=2, budget_vnd=600_000,
    )


def m3_request(name: str) -> M3RetrievalSearchRequest:
    return M3RetrievalSearchRequest(query=name)


def test_label_files_match():
    root = Path(__file__).resolve().parents[3]
    assert (root/"packages/shared/src/insight-labels.json").read_bytes() == (root/"apps/api/app/core/insight_labels.json").read_bytes()
    assert len(LABELS) == 55
    assert LABELS["ai:mot_minh"]["vi"] == "Một mình"
    assert DIET_LABELS <= LABELS.keys()


def test_visible_statuses_follow_real_data_only(monkeypatch):
    monkeypatch.setattr(settings, "real_data_only", True)
    assert visible_poi_statuses() == ["verified", "community"]
    monkeypatch.setattr(settings, "real_data_only", False)
    assert visible_poi_statuses() == ["verified", "community", "simulated"]


def test_community_place_is_public_in_real_mode(client, db_session, community_poi, monkeypatch):
    _poi(db_session, "Quán mô phỏng", "simulated")
    _poi(db_session, "Quán thiếu bằng chứng", "verified")
    db_session.add(POIAlias(poi_id=community_poi.id, alias_type="legacy_id", alias_value="old-che-id"))
    db_session.commit()
    monkeypatch.setattr(settings, "real_data_only", True)
    assert [p["id"] for p in client.get("/api/pois?scope=citywide").json()] == [community_poi.id]
    assert client.get(f"/api/pois/{community_poi.id}?scope=citywide").status_code == 200
    assert client.get("/api/pois/old-che-id?scope=citywide").json()["id"] == community_poi.id
    assert client.get("/api/pois?scope=citywide&verified_only=true").json() == []


def test_archived_community_place_is_hidden(client, db_session, community_poi):
    community_poi.catalog_status = "archived"; db_session.commit()
    assert client.get(f"/api/pois/{community_poi.id}?scope=citywide").status_code == 404
    assert client.get("/api/pois?scope=citywide").json() == []


def test_community_place_shows_in_home_collections(client, db_session, community_poi):
    db_session.add(SiteCollection(title="Trong hẻm", place_ids=[community_poi.id], is_active=True))
    db_session.commit()
    places = client.get("/api/content/home").json()["collections"][0]["places"]
    assert [p["id"] for p in places] == [community_poi.id]
    community_poi.catalog_status = "archived"; db_session.commit()
    assert client.get("/api/content/home").json()["collections"] == []


def _found(db_session, poi: POI) -> tuple[bool, bool, bool, bool]:
    """Whether the place reaches the Top 5 (candidates or diagnostics), the chat search, its aliases and its context."""
    nodes, diagnostics, _ = generate_m5_candidates(db_session, m5_request(near=poi))
    return (
        poi.id in {n.poi_id for n in nodes} | {d.poi_id for d in diagnostics},
        poi.id in {i.poi_id for i in search_unified_pois(db_session, m3_request(poi.name)).items},
        poi.id in _load_poi_aliases(db_session)[1],
        poi.id in {p.id for p in _catalog_context(poi.name, db_session)[0]},
    )


def test_community_place_stays_out_of_top5_and_chat(db_session, community_poi):
    assert _found(db_session, community_poi) == (False, False, False, False)
    community_poi.verification_status = "simulated"; db_session.commit()  # control: same data, other status
    assert _found(db_session, community_poi) == (True, True, True, True)


@pytest.mark.parametrize("action", ["hide", "draft"])
def test_place_an_admin_hides_stays_out_of_top5_and_chat(client, db_session, community_poi, verified_poi, monkeypatch, action):
    monkeypatch.setattr(settings, "real_data_only", True)
    headers = bearer_for(make_user(db_session, "admin"))
    response = client.post(f"/api/admin/places/{community_poi.id}/status", json={"action": action}, headers=headers)
    assert response.status_code == 200, response.text
    assert community_poi.verification_status in {"hidden", "draft"}
    assert _found(db_session, community_poi) == (False, False, False, False)
    assert _found(db_session, verified_poi)[:3] == (True, True, True)  # control


# status -> may be scheduled, is in the public geo catalog; simulated ones only outside real-data mode
STATUS_RULES = {
    "verified": (True, True), "community": (False, True), "unverified": (False, True), "pending_review": (False, True),
    "draft": (False, False), "hidden": (False, False), "rejected": (False, False), "pending": (False, False),
}


@pytest.mark.parametrize("real", [True, False])
def test_shared_predicates(db_session, monkeypatch, real):
    monkeypatch.setattr(settings, "real_data_only", real)
    rules = STATUS_RULES | {"simulated": (not real, not real), "mock": (False, not real)}
    for status in rules:
        _poi(db_session, status, status)
        _poi(db_session, f"archived {status}", status).catalog_status = "archived"
    db_session.commit()
    names = [set(db_session.scalars(select(POI.name).where(rule()))) for rule in (schedulable, in_public_geo_catalog)]
    assert names == [{status for status, allowed in rules.items() if allowed[i]} for i in (0, 1)]


@pytest.mark.parametrize("status, offered", [("simulated", True), ("pending", False), ("hidden", False), ("rejected", False)])
def test_top5_offers_only_experiences_travelers_may_see(db_session, sample_experience, status, offered):
    sample_experience.verification_status = status
    add_slot(db_session, sample_experience, start="2030-10-01T02:00:00+00:00")
    db_session.commit()
    nodes, diagnostics, _ = generate_m5_candidates(db_session, m5_request(near=sample_experience.poi))
    assert (sample_experience.id in {n.experience_id for n in nodes}) is offered
    assert sample_experience.name not in {d.detail for d in diagnostics}


def test_directions_treat_community_like_verified_place_without_entrance(db_session, community_poi, verified_poi, monkeypatch):
    monkeypatch.setattr(settings, "real_data_only", True)
    a, b = (select_entrance_for_poi(db_session, p.id, "motorbike") for p in (community_poi, verified_poi))
    assert (a.status, a.warning) == (b.status, b.warning)
    assert a.warning != "POI_UNAVAILABLE"
    entrance = POIEntrance(poi_id=community_poi.id, label="Cổng", latitude=10.775, longitude=106.7, geom=WKTElement("POINT(106.7 10.775)", srid=4326))
    db_session.add(entrance)
    db_session.commit()
    assert _coordinates(RouteEndpoint(latitude=10.775, longitude=106.7, entrance_id=entrance.id), db_session) == (10.775, 106.7)


def test_experience_on_community_place_is_not_bookable(client, community_experience, monkeypatch):
    monkeypatch.setattr(settings, "real_data_only", True)
    assert client.get(f"/api/experiences/{community_experience.id}").status_code == 404


INSIGHT_FIELDS = {"summary", "tips", "cautions", "labels", "people_count", "latest_month", "diet_note", "position"}


def _labelled(db_session, name: str, labels: dict[str, str]) -> POI:
    poi = _poi(db_session, name, VerificationStatus.COMMUNITY.value)
    db_session.add(PlaceInsight(
        poi_id=poi.id, source_key=f"test:{name}", area="q1", labels=labels, summary="Ổn.", people_count=1,
        latest_month="2026-11", position={"source": "osm", "ref": "node/2", "license": "ODbL-1.0"},
        generated_at=datetime.now(timezone.utc),
    ))
    db_session.commit()
    return poi


def _listed(client, *labels: str) -> set[str]:
    response = client.get("/api/pois", params={"scope": "citywide", "label": list(labels)})
    assert response.status_code == 200
    return {p["name"] for p in response.json()}


def test_insight_is_returned_without_internal_fields(client, community_poi):
    detail = client.get(f"/api/pois/{community_poi.id}?scope=citywide").json()
    listed = client.get("/api/pois?scope=citywide").json()[0]
    for place in (detail, listed):
        assert set(place["insight"]) == INSIGHT_FIELDS
        assert place["insight"]["labels"] == {"ai:mot_minh": "ke"}
        assert (place["data_mode"], place["data_status"], place["source_evidence"]) == ("real", "unverified", [])


def test_place_without_insight_returns_null(client, sample_experience):
    poi = client.get(f"/api/pois/{sample_experience.poi_id}?scope=citywide").json()
    assert poi["insight"] is None
    assert (poi["data_mode"], poi["data_status"]) == ("simulated", "simulated")


def test_withdrawn_insight_on_existing_place_returns_null(client, db_session, community_poi):
    db_session.get(PlaceInsight, community_poi.id).active = False
    db_session.commit()
    assert client.get(f"/api/pois/{community_poi.id}?scope=citywide").json()["insight"] is None
    assert client.get("/api/pois?scope=citywide").json()[0]["insight"] is None
    assert _listed(client, "ai:mot_minh") == set()


def test_label_filter_or_within_group_and_across_groups(client, db_session):
    _labelled(db_session, "A", {"ai:cap_doi": "ke", "gu:ca_phe": "ke"})
    _labelled(db_session, "B", {"ai:ban_be": "ke", "gu:ca_phe": "ke"})
    _labelled(db_session, "C", {"ai:cap_doi": "ke"})
    _poi(db_session, "D", "simulated")
    assert _listed(client) == {"A", "B", "C", "D"}
    assert _listed(client, "ai:cap_doi", "ai:ban_be", "gu:ca_phe") == {"A", "B"}
    assert _listed(client, "ai:cap_doi") == {"A", "C"}


def test_inferred_label_does_not_match_filter(client, db_session):
    _labelled(db_session, "A", {"ai:cap_doi": "suy"})
    assert _listed(client, "ai:cap_doi") == set()


def test_label_filter_together_with_verified_only(client, db_session):
    _labelled(db_session, "A", {"ai:cap_doi": "ke"})
    _labelled(db_session, "B", {"ai:cap_doi": "ke"}).verification_status = "verified"
    _poi(db_session, "C", "verified")
    db_session.commit()
    repository_rule = patch.object(ExperienceRepository, "_is_listable", return_value=True)  # evidence is not the subject here
    with repository_rule:
        response = client.get("/api/pois", params={"scope": "citywide", "label": "ai:cap_doi", "verified_only": True})
    assert [p["name"] for p in response.json()] == ["B"]


@pytest.mark.parametrize("broken", [{"labels": {"ai:cap_doi": "bịa"}}, {"labels": ["ai:cap_doi"]}, {"position": {}}, {"tips": "Bí mật"}])
def test_malformed_insight_is_skipped_and_logged_without_its_text(client, db_session, caplog, broken):
    good, bad = (_labelled(db_session, name, {"ai:cap_doi": "ke"}) for name in ("Lành", "Hỏng"))
    row = db_session.get(PlaceInsight, bad.id)
    for name, value in ({"summary": "Bí mật"} | broken).items():
        setattr(row, name, value)
    db_session.commit()
    places = {p["name"]: p["insight"] for p in client.get("/api/pois?scope=citywide").json()}
    assert places["Lành"] and places["Hỏng"] is None
    assert client.get(f"/api/pois/{bad.id}?scope=citywide").json()["insight"] is None
    assert _listed(client, "ai:cap_doi") == {"Lành"}
    assert bad.id in caplog.text and good.id not in caplog.text and "Bí mật" not in caplog.text


def test_unknown_label_is_422(client):
    response = client.get("/api/pois?label=ai:khong_co")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNKNOWN_LABEL"


def test_list_loads_insights_with_one_query(client, db_session):
    for name in "ABC":
        _labelled(db_session, name, {})
    statements: list[str] = []

    def record(conn, cursor, statement, *args):
        statements.append(statement)

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", record)
    try:
        assert len(client.get("/api/pois?scope=citywide").json()) == 3
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert sum("place_insights" in statement for statement in statements) == 1
