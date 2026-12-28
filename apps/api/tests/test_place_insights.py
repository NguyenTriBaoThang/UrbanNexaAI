from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from geoalchemy2.elements import WKTElement
from sqlalchemy import event, select

from app.core.config import settings
from app.core.enums import VerificationStatus
from app.models.entities import POI, Experience, Itinerary, POIAlias, POIEntrance, SiteCollection
from app.models.insight_entities import PlaceInsight
from app.repositories.experience_repository import ExperienceRepository
from app.schemas.geo_catalog import CorridorSearchRequest
from app.schemas.m3_chat import M3RetrievalSearchRequest
from app.schemas.m5_planner import StructuredTripRequest
from app.schemas.planner import PlanRequest
from app.schemas.routing import RouteEndpoint
from app.services.catalog_h3_geometry import lat_lon_to_cell
from app.services.catalog_hybrid_query import get_h3_cell_detail, search_catalog_pois, summarize_h3_cells
from app.services.catalog_hybrid_query import search_corridor_pois as search_geo_corridor
from app.services.chat_response_service import _catalog_context
from app.services.m3.grounding import verify_response_grounding
from app.services.m3.orchestrator import _format_plan_comparison, _load_poi_aliases
from app.services.m3.retrieval import search_unified_pois
from app.services.m5.candidates import generate_m5_candidates
from app.services.m5.optimizer import optimize_top5_from_db
from app.services.m5.ranking import _dominates
from app.services.place_insights import (
    DIET_LABELS, LABELS, in_public_geo_catalog, schedulable, visible_poi_statuses,
)
from app.services.planner_service import NoFeasiblePlan, PlannerService
from app.services.replanning_service import ReplanningService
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


def test_community_place_reaches_top5_and_chat(db_session, community_poi):
    assert _found(db_session, community_poi) == (True, True, True, True)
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
    "verified": (True, True), "community": (True, True), "unverified": (False, True), "pending_review": (False, True),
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


def test_verified_experience_on_community_place_is_bookable(client, community_experience, evidence_for, monkeypatch):
    monkeypatch.setattr(settings, "real_data_only", True)
    evidence_for(community_experience)
    response = client.get(f"/api/experiences/{community_experience.id}")
    assert response.status_code == 200
    assert (response.json()["poi"]["trust"], response.json()["poi"]["data_status"]) == ("community", "unverified")


def test_community_status_never_makes_an_experience_bookable(db_session, community_experience):
    community_experience.verification_status = "community"; db_session.commit()
    assert ExperienceRepository(db_session).get_experience(community_experience.id) is None
    add_slot(db_session, community_experience, start="2030-10-01T02:00:00+00:00")
    nodes, _, _ = generate_m5_candidates(db_session, m5_request(near=community_experience.poi))
    assert {n.stop_kind for n in nodes} == {"FREE_VISIT"}


def test_free_visit_node_carries_its_price_basis_and_trust(db_session, community_poi):
    node = next(n for n in generate_m5_candidates(db_session, m5_request(near=community_poi))[0] if n.poi_id == community_poi.id)
    assert (node.pricing.basis, node.trust, node.people_count) == ("unknown", "community", 2)


def test_require_verified_leaves_community_and_expired_places_out(db_session, community_poi, verified_poi, evidence_for):
    request = m5_request(near=community_poi).model_copy(update={"require_verified": True})
    source = evidence_for(verified_poi)
    assert {n.poi_id for n in generate_m5_candidates(db_session, request)[0]} == {verified_poi.id}
    source.expires_at = datetime.now(timezone.utc) - timedelta(days=1); db_session.commit()
    assert generate_m5_candidates(db_session, request)[0] == []


EXPIRED = {"expires_at": datetime.now(timezone.utc) - timedelta(days=1)}


def test_place_with_an_expired_source_stays_listed_but_not_as_verified(client, db_session, verified_poi, evidence_for, monkeypatch):
    monkeypatch.setattr(settings, "real_data_only", True)
    evidence_for(verified_poi, **EXPIRED)
    assert client.get(f"/api/pois/{verified_poi.id}?scope=citywide").json()["trust"] == "recheck"
    assert [p["trust"] for p in client.get("/api/pois?scope=citywide").json()] == ["recheck"]
    assert client.get("/api/pois?scope=citywide&verified_only=true").json() == []
    assert _found(db_session, verified_poi)[3] is False  # its catalog context waits for a new check


def test_verified_place_with_stories_but_no_source_is_listed_as_community(client, db_session, community_poi, monkeypatch):
    monkeypatch.setattr(settings, "real_data_only", True)
    community_poi.verification_status = "verified"; db_session.commit()
    assert client.get(f"/api/pois/{community_poi.id}?scope=citywide").json()["trust"] == "community"
    db_session.get(PlaceInsight, community_poi.id).active = False; db_session.commit()
    assert client.get(f"/api/pois/{community_poi.id}?scope=citywide").status_code == 404


def test_current_source_makes_a_place_verified(client, verified_poi, evidence_for, monkeypatch):
    monkeypatch.setattr(settings, "real_data_only", True)
    evidence_for(verified_poi)
    assert [p["trust"] for p in client.get("/api/pois?scope=citywide&verified_only=true").json()] == ["verified"]


def test_lapsed_hours_are_left_out_wherever_travelers_read_them(client, db_session, verified_poi, evidence_for):
    verified_poi.opening_hours, verified_poi.h3_r9 = "08:00-20:00", None
    verified_poi.details = {"open_hours": "8-20", "venue_facts": {"public_hours": "8-20", "note": "giữ"}}
    source = evidence_for(verified_poi, "opening_hours")

    def read():
        place = client.get(f"/api/pois/{verified_poi.id}?scope=citywide").json()
        geo = client.get("/api/catalog/pois", params={"id": verified_poi.id}).json()["items"][0]
        card = search_unified_pois(db_session, m3_request(verified_poi.name)).items[0]
        node = generate_m5_candidates(db_session, m5_request(near=verified_poi))[0][0]
        return place["opening_hours"], place["details"], geo["opening_hours"], card.opening_hours, node.hours_known

    hours = "08:00-20:00"
    assert read() == (hours, verified_poi.details, hours, hours, True)
    source.expires_at = EXPIRED["expires_at"]; db_session.commit()
    assert read() == (None, {"venue_facts": {"note": "giữ"}}, None, None, False)
    # An admin saves back what the list shows, so there the old hours stay.
    assert search_catalog_pois(db_session, poi_id=verified_poi.id, include_hidden=True).items[0].opening_hours == hours


def test_lapsed_hours_are_unknown_when_filtering_by_time(db_session, verified_poi, evidence_for):
    verified_poi.opening_hours, verified_poi.h3_r9 = "08:00-20:00", lat_lon_to_cell(10.775, 106.7, 9)
    source = evidence_for(verified_poi, "opening_hours")
    noon = datetime(2030, 10, 1, 5, tzinfo=timezone.utc)
    line = CorridorSearchRequest(coordinates=[(10.774, 106.7), (10.776, 106.7)], buffer_m=300, open_at=noon)

    def read():
        cell = get_h3_cell_detail(db_session, verified_poi.h3_r9, open_at=noon)
        cells = summarize_h3_cells(db_session, resolution=9, open_at=noon).cells
        return (
            search_catalog_pois(db_session, open_at=noon).total, search_geo_corridor(db_session, line).total,
            *((c.open_at_count, c.missing_hours_count) for c in (cell.cell, *cells)), cell.pois[0].open_state,
        )

    assert read() == (1, 1, (1, 0), (1, 0), "open")
    source.expires_at = EXPIRED["expires_at"]; db_session.commit()
    assert read() == (0, 0, (0, 1), (0, 1), "unknown")  # exactly like a place whose hours nobody gave


def test_entrance_counts_lapsed_hours_as_unknown(db_session, verified_poi, evidence_for):
    verified_poi.opening_hours = "08:00-20:00"
    gate = POIEntrance(poi_id=verified_poi.id, label="Cổng", access_type="main", latitude=10.775, longitude=106.7, geom=verified_poi.geom)
    db_session.add(gate)
    source = evidence_for(verified_poi, "opening_hours")
    night = datetime(2030, 10, 1, 16, tzinfo=timezone.utc)

    def pick(**options):
        return select_entrance_for_poi(db_session, verified_poi.id, "walking", at_time=night, **options)

    assert (pick().warning, pick(explicit_entrance_id=gate.id).warning) == ("POI_CENTER_FALLBACK_ENTRANCES_CLOSED", "ENTRANCE_OUTSIDE_HOURS")
    source.expires_at = EXPIRED["expires_at"]; db_session.commit()
    assert pick().entrance_id == pick(explicit_entrance_id=gate.id).entrance_id == gate.id


def test_chat_card_never_shows_zero_for_an_unknown_price(db_session, community_poi, sample_experience):
    def card():
        return search_unified_pois(db_session, m3_request(community_poi.name)).items[0]

    assert (card().price_vnd, card().price_unknown) == (None, True)
    community_poi.ticket_info = "Miễn phí"; db_session.commit()
    assert (card().price_vnd, card().price_unknown) == (0, False)
    sample_experience.poi, sample_experience.verification_status = community_poi, "pending"; db_session.commit()
    assert (card().price_vnd, card().price_unknown) == (None, True)


@pytest.mark.parametrize("place, status, source, trust", [
    ("community", "verified", {}, "verified"),
    ("simulated", "simulated", None, "simulated"),
    ("community", "verified", None, None),
    ("community", "verified", EXPIRED, None),
    ("community", "simulated", None, None),  # like the older planner: a sample session needs a sample place
])
def test_top5_offers_a_session_only_where_its_page_opens(db_session, community_experience, evidence_for, place, status, source, trust):
    poi = community_experience.poi
    poi.verification_status, community_experience.verification_status = place, status
    slot = add_slot(db_session, community_experience, start="2030-10-01T02:00:00+00:00")
    if source is not None:
        evidence_for(community_experience, **source)
    nodes = [n for n in generate_m5_candidates(db_session, m5_request(near=poi))[0] if n.poi_id == poi.id]
    assert (ExperienceRepository(db_session).get_experience(community_experience.id) is not None) is (trust is not None)
    session = [(n.stop_kind, n.slot_id, n.pricing.basis, n.trust) for n in nodes]
    if trust:
        assert session == [("BOOKED_SLOT", slot.id, "listed", trust)]
    else:  # the place itself stays, at a price nobody knows
        assert session == [("FREE_VISIT", None, "unknown", "community")]


def test_chat_card_and_planner_agree_on_the_price_of_a_place(db_session, community_experience, evidence_for):
    poi = community_experience.poi
    community_experience.price_vnd, community_experience.price_basis = 100_000, "per_group"
    source = evidence_for(community_experience)

    def prices():
        card = search_unified_pois(db_session, m3_request(poi.name)).items[0]
        node = next(
            n for n in generate_m5_candidates(db_session, m5_request(near=poi))[0] if n.poi_id == poi.id and n.stop_kind == "FREE_VISIT"
        )
        assert (card.cost_basis, card.price_level) == (node.pricing.basis, node.pricing.level)
        assert card.price_unknown is (card.cost_basis == "unknown")
        return card.cost_basis, card.price_vnd

    assert prices() == ("unknown", None)  # what a session costs is not what the place costs
    # Six people share the group price, so 150,000 is not too little for them.
    tight = m3_request(poi.name).model_copy(update={"max_budget_vnd": 150_000, "party_size": 6})
    assert poi.id in {c.poi_id for c in search_unified_pois(db_session, tight).items}
    source.expires_at = EXPIRED["expires_at"]; db_session.commit()
    assert prices() == ("unknown", None)
    poi.verification_status, poi.ticket_price_vnd = "verified", 40_000
    evidence_for(poi, "ticket_price_vnd")
    assert prices() == ("listed", 40_000)


def test_a_source_for_an_older_version_of_the_place_is_not_quoted(db_session, verified_poi, evidence_for):
    verified_poi.source_url = "https://example.org/place"
    source = evidence_for(verified_poi)

    def quoted():
        card = search_unified_pois(db_session, m3_request(verified_poi.name)).items[0]
        node = generate_m5_candidates(db_session, m5_request(near=verified_poi))[0][0]
        assert (card.source_url, card.verified_at) == (node.source_url, node.verified_at)
        return card.source_url

    source.verified_at = source.observed_at; db_session.commit()
    assert quoted() == source.source_uri
    verified_poi.data_revision += 1; db_session.commit()
    assert quoted() == "https://example.org/place"


def test_plan_total_leaves_unknown_prices_out(client, db_session, community_poi, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    level = _labelled(db_session, "Quán có mức giá", {"tien:vua": "ke"})
    for poi in (community_poi, level):
        poi.opening_hours = "08:00-20:00"
    db_session.commit()
    request = m5_request(near=community_poi).model_copy(update={"min_stops": 2})  # with the final route check on
    both = optimize_top5_from_db(db_session, request).plans[0]
    stops = {s.poi_id: s for s in both.stops}
    assert (stops[level.id].cost_vnd, stops[level.id].cost_basis, stops[level.id].price_level) == (300_000, "level", "vua")
    assert (stops[community_poi.id].cost_vnd, stops[community_poi.id].cost_basis) == (None, "unknown")
    assert (stops[community_poi.id].trust, stops[community_poi.id].people_count, stops[community_poi.id].hours_known) == ("community", 2, True)
    assert (both.total_cost_vnd, both.cost_estimated, both.unknown_price_count) == (300_000, True, 1)
    assert both.confidence_level == "low"
    assert not any("chi phí" in text.casefold() for text in both.strengths)

    text = _format_plan_comparison([both], None)
    assert "ước tính 300,000 ₫, chưa gồm 1 điểm chưa rõ giá" in text
    unknown_only = both.model_copy(update={"stops": [stops[community_poi.id]], "total_cost_vnd": 0})
    assert "0 ₫" not in _format_plan_comparison([unknown_only], None)
    assert verify_response_grounding(
        reply_text=text, poi_cards=[], route_card=None, plan_previews=[both], valid_poi_ids={community_poi.id, level.id},
    ).is_grounded

    saved = client.post("/api/itineraries/top5/select-and-hold", headers=bearer_for(make_user(db_session, "traveler")), json={
        "plan": both.model_dump(mode="json"), "trip_request": request.model_dump(mode="json"), "idempotency_key": "idem-unknown-price",
    })
    assert saved.status_code == 201, saved.text
    assert db_session.get(Itinerary, saved.json()["itinerary_id"]).estimated_cost_vnd == 300_000


def test_unknown_price_never_beats_a_known_one():
    def plan(cost: int, unknown: tuple[str, ...] = (), *, status: str = "ok") -> SimpleNamespace:
        stops = [SimpleNamespace(poi_id=poi_id, cost_basis="unknown") for poi_id in unknown]
        return SimpleNamespace(utility=SimpleNamespace(fit_score=0.5), sim=SimpleNamespace(
            stops=stops, legs=[SimpleNamespace(status=status)], total_cost_vnd=cost, total_travel_sec=60, total_wait_sec=0))

    assert _dominates(plan(0), plan(100))
    assert not _dominates(plan(0, status="fallback_haversine"), plan(100))
    assert not _dominates(plan(0, ("a",)), plan(100))
    assert _dominates(plan(0, ("a",)), plan(100, ("a", "b")))


def test_zero_budget_takes_only_free_places(db_session, community_poi):
    community_poi.opening_hours = "08:00-20:00"; db_session.commit()
    request = m5_request(near=community_poi).model_copy(update={"budget_vnd": 0, "verify_final_routes": False})
    assert optimize_top5_from_db(db_session, request).plans == []
    community_poi.ticket_info = "Miễn phí"; db_session.commit()
    plan = optimize_top5_from_db(db_session, request).plans[0]
    assert [(s.cost_vnd, s.cost_basis) for s in plan.stops] == [(0, "free")]


@pytest.fixture
def approved_slot(db_session, community_experience, evidence_for):
    """An open slot, with its own source, of an approved experience on a community place."""
    now = datetime.now(timezone.utc)
    slot = add_slot(db_session, community_experience, start="2030-10-01T02:00:00+00:00", status="open")
    slot.confirmed_at, slot.expires_at = now - timedelta(days=1), now + timedelta(days=1)
    for target in (community_experience, slot):
        evidence_for(target)
    return slot


def test_replanning_offers_an_approved_experience_on_a_community_place(db_session, approved_slot):
    lost = Experience(name="Ca bị hủy", title="Ca bị hủy", description="", intent_tags=["handicraft"], is_hands_on=False)
    affected = SimpleNamespace(id="s1", experience_id="lost", experience=lost, is_locked=False, locked=False, cost_vnd=0,
                               cost_basis=None, slot_id="lost", poi_id="lost", poi=SimpleNamespace(latitude=10.775, longitude=106.7))
    itinerary = SimpleNamespace(
        start_time=datetime(2030, 10, 1, 1, tzinfo=timezone.utc), return_deadline=datetime(2030, 10, 1, 9, tzinfo=timezone.utc),
        target_intents={"handicraft": 1.0}, budget_vnd=1_000_000, group_size=2, travel_mode="motorcycle",
        origin_latitude=None, origin_longitude=None, destination_latitude=None, destination_longitude=None, constraints={},
    )
    affected.itinerary = itinerary
    options = ReplanningService(db_session, None)._options(itinerary, affected, [affected])
    assert [option.slot.id for option in options] == [approved_slot.id]


def test_planner_uses_an_approved_experience_on_a_community_place(db_session, approved_slot, monkeypatch):
    monkeypatch.setattr("app.services.planner_service.daily_forecast", lambda *args: None)
    request = PlanRequest(
        start_at="2030-10-01T01:00:00Z", end_at="2030-10-01T09:00:00Z", group_size=2, budget_vnd=1_000_000,
        intent_weights={"handicraft": 1.0},
    )
    service = PlannerService(db_session)
    result = service.plan(request, persist=False)
    assert [(s["poi"]["trust"], s["poi"]["data_mode"]) for s in result["stops"]] == [("community", "real")]
    assert "UNVERIFIED_DATA" in result["explanation"]["reason_codes"]
    assert not {"STALE_DATA", "VERIFIED_DATA"} & set(result["explanation"]["reason_codes"])
    with pytest.raises(NoFeasiblePlan) as error:
        service.plan(request.model_copy(update={"require_verified": True}), persist=False)
    assert error.value.code == "VERIFIED_CATALOG_EMPTY"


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


def test_label_filter_together_with_verified_only(client, db_session, evidence_for):
    _labelled(db_session, "A", {"ai:cap_doi": "ke"})
    told = _labelled(db_session, "B", {"ai:cap_doi": "ke"})
    told.verification_status = "verified"
    for poi in (told, _poi(db_session, "C", "verified")):
        evidence_for(poi)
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
    assert {n.poi_id for n in generate_m5_candidates(db_session, m5_request(near=bad))[0]} == {good.id, bad.id}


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
