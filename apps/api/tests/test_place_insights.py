from datetime import datetime, timezone
from pathlib import Path

import pytest
from geoalchemy2.elements import WKTElement

from app.core.config import settings
from app.core.enums import VerificationStatus
from app.models.entities import POI, POIAlias, POIEntrance, SiteCollection
from app.models.insight_entities import PlaceInsight
from app.schemas.m3_chat import M3RetrievalSearchRequest
from app.schemas.m5_planner import StructuredTripRequest
from app.schemas.routing import RouteEndpoint
from app.services.chat_response_service import _catalog_context
from app.services.m3.orchestrator import _load_poi_aliases
from app.services.m3.retrieval import search_unified_pois
from app.services.m5.candidates import generate_m5_candidates
from app.services.place_insights import DIET_LABELS, LABELS, visible_poi_statuses
from app.services.routing_entrances import select_entrance_for_poi
from app.services.routing_service import _coordinates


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
        summary="Chè ngon.", tips=[], cautions=[], people_count=2, latest_month="2026-11", position={},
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


def test_community_place_stays_out_of_top5_and_chat(db_session, community_poi):
    def found():
        nodes, _, _ = generate_m5_candidates(db_session, m5_request(near=community_poi))
        return (
            community_poi.id in {n.poi_id for n in nodes},
            community_poi.id in {i.poi_id for i in search_unified_pois(db_session, m3_request(community_poi.name)).items},
            community_poi.id in _load_poi_aliases(db_session)[1],
            community_poi.id in {p.id for p in _catalog_context(community_poi.name, db_session)[0]},
        )

    assert found() == (False, False, False, False)
    community_poi.verification_status = "simulated"; db_session.commit()  # control: same data, other status
    assert found() == (True, True, True, True)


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
