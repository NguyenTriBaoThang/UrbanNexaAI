"""GeoAI catalog: opening hours, H3 hierarchy, boundaries, hybrid queries, publishing, propagation and dedup."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from geoalchemy2.elements import WKTElement
from sqlalchemy import select

from app.api.routes.admin_geo_catalog import process_pending_catalog_outbox
from app.models.entities import (
    POI,
    AdminH3Lookup,
    AdministrativeUnit,
    Booking,
    CatalogOutboxEvent,
    Evidence,
    ExperienceSlot,
    Itinerary,
    ItineraryStop,
    POIAlias,
    POIVersion,
    Provider,
)
from app.repositories.experience_repository import ExperienceRepository
from app.schemas.geo_catalog import (
    CorridorSearchRequest,
    DuplicateDecisionRequest,
    DuplicateScanRequest,
    EntranceInput,
    MapOpsTaskCreateRequest,
    POIDraftCreateOrEditRequest,
    POIPublishRequest,
    POIRollbackRequest,
    StagingImportRecord,
    StagingPackageImportRequest,
)
from app.services.catalog_boundaries import (
    assign_point_to_admin_unit,
    ensure_pilot_boundaries_seeded,
    rebuild_admin_h3_lookup,
)
from app.services.catalog_dedup import (
    decide_duplicate_candidate,
    evaluate_labeled_duplicate_pairs,
    import_staging_package,
    scan_cross_border_duplicates,
    score_poi_pair,
)
from app.services.catalog_h3_geometry import (
    cell_to_children,
    cell_to_parent,
    classify_cell_against_multipolygon,
    extract_multipolygon,
    grid_disk,
    lat_lon_to_cell,
    validate_lat_lon,
    validate_polygon_geojson,
)
from app.services.catalog_hours import evaluate_poi_hours, parse_opening_hours_text
from app.services.catalog_hybrid_query import (
    query_pois_by_admin_unit_hybrid,
    resolve_poi_id_or_alias,
    search_catalog_pois,
    search_corridor_pois,
    summarize_h3_cells,
)
from app.services.catalog_mapops import (
    OptimisticLockConflictError,
    TaskScopeConflictError,
    compute_mapops_kpi,
    compute_poi_quality_score,
    compute_spatial_coverage,
    create_mapops_task,
    create_poi_entrance,
    publish_poi_atomic,
    rollback_poi_version,
    save_poi_draft,
)
from tests.helpers import bearer_for, make_user

HCMC = ZoneInfo("Asia/Ho_Chi_Minh")


def _poi(db, name, lat, lon, *, category="cafe", address="", status="published", **kw) -> POI:
    poi = POI(
        name=name,
        latitude=lat,
        longitude=lon,
        geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
        category=category,
        address=address,
        catalog_status=status,
        verification_status=kw.pop("verification_status", "simulated"),
        **kw,
    )
    db.add(poi)
    db.commit()
    return poi


# --------------------------------------------------------------------------- opening hours


def test_multi_window_hours_with_lunch_break_and_unknown_is_not_closed():
    sched = {
        "days": {d: [{"open": "08:00", "close": "11:30"}, {"open": "13:30", "close": "21:00"}] for d in
                 ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}
    }
    mon = datetime(2026, 12, 21, tzinfo=HCMC)  # Monday
    assert evaluate_poi_hours(sched, None, mon.replace(hour=9)).state == "open"
    assert evaluate_poi_hours(sched, None, mon.replace(hour=12)).state == "closed"
    unknown = evaluate_poi_hours(None, None, mon.replace(hour=9))
    assert unknown.state == "unknown" and unknown.missing_hours is True


def test_overnight_window_and_temporary_closure():
    sched = {"days": {"fri": [{"open": "18:00", "close": "02:00"}], "sat": []}}
    fri_late = datetime(2026, 12, 25, 23, 30, tzinfo=HCMC)
    sat_early = datetime(2026, 12, 26, 1, 0, tzinfo=HCMC)
    sat_noon = datetime(2026, 12, 26, 12, 0, tzinfo=HCMC)
    assert evaluate_poi_hours(sched, None, fri_late).state == "open"
    assert evaluate_poi_hours(sched, None, sat_early).state == "open"
    assert evaluate_poi_hours(sched, None, sat_noon).state == "closed"
    closed = evaluate_poi_hours({"temporarily_closed": True, "days": {}}, None, fri_late)
    assert closed.state == "temporarily_closed"


def test_holiday_override_and_text_parser():
    sched = {"days": {"fri": [{"open": "09:00", "close": "17:00"}]}, "holiday_overrides": {"2026-12-25": []}}
    assert evaluate_poi_hours(sched, None, datetime(2026, 12, 25, 10, 0, tzinfo=HCMC)).state == "closed"
    parsed = parse_opening_hours_text("Mo-Fr 08:00-17:00; Sa 08:00-12:00; Su off")
    assert parsed["days"]["mon"] == [{"open": "08:00", "close": "17:00"}]
    assert parsed["days"]["sun"] == []
    assert parse_opening_hours_text("") == {}


# --------------------------------------------------------------------------- H3 hierarchy


def test_lat_lon_order_is_validated():
    with pytest.raises(ValueError):
        validate_lat_lon(106.7, 10.77)  # swapped
    assert validate_lat_lon(10.77, 106.7) == (10.77, 106.7)


def test_parent_children_partition_without_double_counting():
    r8 = lat_lon_to_cell(10.7769, 106.7009, 8)
    children = cell_to_children(r8, 9)
    assert len(children) == len(set(children)) == 7
    assert {cell_to_parent(c, 8) for c in children} == {r8}
    r9 = lat_lon_to_cell(10.7769, 106.7009, 9)
    assert cell_to_parent(r9, 8) == lat_lon_to_cell(*(_center(r9)), 8) or cell_to_parent(r9, 8) in {
        cell_to_parent(c, 8) for c in grid_disk(r9, 1)
    }
    assert len(grid_disk(r9, 2)) == 19


def _center(cell):
    from app.services.catalog_h3_geometry import cell_to_lat_lon

    return cell_to_lat_lon(cell)


def test_polygon_validation_quarantines_self_intersection_and_keeps_holes():
    bowtie = {"type": "Polygon", "coordinates": [[[0, 0], [2, 2], [2, 0], [0, 2], [0, 0]]]}
    assert not validate_polygon_geojson(bowtie).is_valid
    holed = {
        "type": "Polygon",
        "coordinates": [
            [[106.69, 10.77], [106.71, 10.77], [106.71, 10.79], [106.69, 10.79], [106.69, 10.77]],
            [[106.699, 10.778], [106.701, 10.778], [106.701, 10.782], [106.699, 10.782], [106.699, 10.778]],
        ],
    }
    result = validate_polygon_geojson(holed)
    assert result.is_valid
    mp = extract_multipolygon(holed)
    hole_cell = lat_lon_to_cell(10.780, 106.700, 11)
    rel, _ratio = classify_cell_against_multipolygon(hole_cell, mp)
    assert rel in {"border", "outside"}  # a cell touching a hole is never "core"


# --------------------------------------------------------------------------- boundaries & hybrid query


@pytest.fixture
def seeded(db_session):
    ensure_pilot_boundaries_seeded(db_session)
    return db_session


def test_ward_codes_keep_leading_zeros_and_history_maps_exist(seeded):
    codes = {u.code for u in seeded.scalars(select(AdministrativeUnit)).all()}
    assert {"07901001", "07901002", "07901003", "07901004"} <= codes
    assert "07926734" in codes  # pre-merger ward kept for history


def test_assignment_comes_from_polygon_and_flags_shared_borders(seeded):
    inside = assign_point_to_admin_unit(seeded, 10.7770, 106.7050)
    assert inside.ward_code == "07901002" and not inside.boundary_ambiguous
    on_edge = assign_point_to_admin_unit(seeded, 10.7845, 106.7000)  # Tân Định / Sài Gòn border
    assert on_edge.boundary_ambiguous is True and len(on_edge.matched_unit_codes) >= 2
    far = assign_point_to_admin_unit(seeded, 10.9, 106.9)
    assert far.admin_unit_id is None


def test_hybrid_lookup_matches_full_polygon_scan_for_every_ward(seeded):
    spots = [
        (10.7900, 106.6900), (10.7770, 106.7050), (10.7845, 106.6990), (10.7845, 106.6975),
        (10.7700, 106.6900), (10.7600, 106.6950), (10.7685, 106.7000), (10.7800, 106.7140),
    ]
    for i, (lat, lon) in enumerate(spots):
        _poi(seeded, f"Spot {i}", lat, lon)
    rebuild_admin_h3_lookup(seeded)
    for unit in seeded.scalars(select(AdministrativeUnit).where(AdministrativeUnit.level == "ward",
                                                               AdministrativeUnit.status == "active")).all():
        full, _ = query_pois_by_admin_unit_hybrid(seeded, unit.id, force_full_polygon=True)
        hybrid, strategy = query_pois_by_admin_unit_hybrid(seeded, unit.id)
        assert strategy == "two_stage_h3_hybrid"
        assert hybrid == full


def test_border_cells_can_belong_to_several_wards_and_r8_rolls_up(seeded):
    for i, (lat, lon) in enumerate([(10.7845, 106.6990), (10.7845, 106.7050), (10.7700, 106.6900)]):
        _poi(seeded, f"Roll {i}", lat, lon)
    rebuild_admin_h3_lookup(seeded)
    multi = seeded.execute(
        select(AdminH3Lookup.h3_cell).where(AdminH3Lookup.resolution == 9).group_by(AdminH3Lookup.h3_cell)
    ).all()
    assert multi  # lookup was built
    r9 = summarize_h3_cells(seeded, resolution=9, include_empty_lookup_cells=False)
    r8 = summarize_h3_cells(seeded, resolution=8, include_empty_lookup_cells=False)
    assert sum(c.published_poi_count for c in r9.cells) == sum(c.published_poi_count for c in r8.cells) == 3


def test_search_hides_drafts_resolves_aliases_and_filters_hours(seeded):
    live = _poi(seeded, "Cà phê Hẻm", 10.7770, 106.7000,
                structured_hours={"days": {d: [{"open": "07:00", "close": "22:00"}] for d in
                                           ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}})
    _poi(seeded, "Bản nháp", 10.7771, 106.7001, status="draft")
    nohours = _poi(seeded, "Không rõ giờ", 10.7772, 106.7002)
    seeded.add(POIAlias(poi_id=live.id, alias_type="legacy_id", alias_value="legacy-77"))
    seeded.commit()

    names = {i.name for i in search_catalog_pois(seeded, q=None, page_size=50).items}
    assert "Bản nháp" not in names and "Cà phê Hẻm" in names
    assert resolve_poi_id_or_alias(seeded, "legacy-77")[0] == live.id
    open_noon = datetime(2026, 12, 21, 12, 0, tzinfo=HCMC)
    open_names = {i.name for i in search_catalog_pois(seeded, open_at=open_noon, page_size=50).items}
    assert open_names == {"Cà phê Hẻm"} and nohours.name not in open_names


def test_radius_and_corridor_cross_ward_borders_and_keep_mandatory(seeded):
    a = _poi(seeded, "North", 10.7860, 106.6990)
    b = _poi(seeded, "South", 10.7835, 106.6990)
    far = _poi(seeded, "Far", 10.7500, 106.7300)
    res = search_catalog_pois(seeded, center_lat=10.7845, center_lon=106.6990, radius_m=400, page_size=50)
    assert {a.id, b.id} <= {i.id for i in res.items} and far.id not in {i.id for i in res.items}
    corridor = search_corridor_pois(
        seeded,
        CorridorSearchRequest(coordinates=[(10.7900, 106.6990), (10.7700, 106.6990)], buffer_m=200,
                              mandatory_poi_ids=[far.id]),
    )
    ids = [i.id for i in corridor.items]
    assert {a.id, b.id, far.id} <= set(ids) and ids[0] == far.id


def _public_reads(client, poi, params) -> dict[str, bool]:
    """Whether each public read shows the place."""
    cell = lat_lon_to_cell(poi.latitude, poi.longitude, 9)
    line = {"coordinates": [[poi.latitude - 0.001, poi.longitude], [poi.latitude + 0.001, poi.longitude]], "buffer_m": 200}
    unit = params["admin_unit_id"]
    responses = {
        "list": client.get("/api/catalog/pois", params={"page_size": 200}),
        "id": client.get("/api/catalog/pois", params={"id": poi.id}),
        "stable key": client.get("/api/catalog/pois", params={"id": poi.stable_key}),
        "alias": client.get("/api/catalog/pois", params={"id": f"alias-{poi.id}"}),
        "unit": client.get("/api/catalog/pois", params={"admin_unit_id": unit, "page_size": 200}),
        "corridor": client.post("/api/catalog/corridor", json=line | {"page_size": 100}),
        "mandatory": client.post("/api/catalog/corridor", json=line | {"mandatory_poi_ids": [poi.id]}),
        "cell": client.get(f"/api/h3/cells/{cell}"),
    }
    assert {r.status_code for r in responses.values()} == {200}
    return {
        name: poi.id in {item["id"] for item in response.json()["pois" if name == "cell" else "items"]}
        for name, response in responses.items()
    }


@pytest.mark.parametrize("built_lookup", [True, False])
def test_public_reads_leave_out_places_that_are_not_public(client, seeded, monkeypatch, built_lookup):
    from app.core.config import settings

    monkeypatch.setattr(settings, "real_data_only", True)
    shown = dict.fromkeys(["verified", "community", "unverified", "pending_review"], True)
    places = {}
    for status in [*shown, "draft", "hidden", "rejected", "pending", "simulated"]:
        poi = places[status] = _poi(seeded, f"Quán {status}", 10.7770, 106.7050, verification_status=status, stable_key=f"key-{status}")
        seeded.add(POIAlias(poi_id=poi.id, alias_type="legacy_id", alias_value=f"alias-{poi.id}"))
    seeded.commit()
    if built_lookup:
        rebuild_admin_h3_lookup(seeded)
    unit = seeded.scalar(select(AdministrativeUnit).where(AdministrativeUnit.code == "07901002")).id
    for status, poi in places.items():
        assert set(_public_reads(client, poi, {"admin_unit_id": unit}).values()) == {shown.get(status, False)}, status
    cells = client.get("/api/h3/cells", params={"resolution": 9, "include_empty": False}).json()
    assert cells["total_unique_pois"] == sum(c["published_poi_count"] for c in cells["cells"]) == len(shown)

    path = "/api/admin/geo-catalog/pois"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=bearer_for(make_user(seeded, "traveler"))).status_code == 403
    admin = bearer_for(make_user(seeded, "admin"))
    for params in ({"page_size": 120}, {"admin_unit_id": unit, "page_size": 120}):
        listed = client.get(path, params=params, headers=admin).json()
        assert {item["id"] for item in listed["items"]} == {poi.id for poi in places.values()}
    for key in (places["hidden"].id, "key-hidden", f"alias-{places['hidden'].id}"):
        assert [i["id"] for i in client.get(path, params={"id": key}, headers=admin).json()["items"]] == [places["hidden"].id]


def test_unknown_price_is_none_not_zero(seeded, sample_experience):
    plain = _poi(seeded, "Không có trải nghiệm", 10.7770, 106.7000)
    prices = {i.id: i.min_price_vnd for i in search_catalog_pois(seeded, page_size=50).items}
    assert prices == {plain.id: None, sample_experience.poi_id: 100_000}
    assert plain.id in {i.id for i in search_catalog_pois(seeded, max_budget_vnd=1, page_size=50).items}


# --------------------------------------------------------------------------- publish / versions / outbox


def _draft_payload(poi: POI, **kw) -> POIDraftCreateOrEditRequest:
    base = dict(poi_id=poi.id, expected_revision=poi.data_revision, name=poi.name, category=poi.category,
                latitude=poi.latitude, longitude=poi.longitude, address=poi.address or "1 Lê Lợi")
    base.update(kw)
    return POIDraftCreateOrEditRequest(**base)


def test_draft_does_not_change_public_data_and_publish_uses_optimistic_lock(seeded):
    poi = _poi(seeded, "Chợ", 10.7725, 106.6980, address="Lê Lợi")
    out = save_poi_draft(seeded, _draft_payload(poi, name="Chợ Bến Thành", latitude=10.7730))
    seeded.refresh(poi)
    assert poi.name == "Chợ" and out["draft_version_number"] >= 2
    with pytest.raises(OptimisticLockConflictError):
        publish_poi_atomic(seeded, poi.id, POIPublishRequest(expected_revision=poi.data_revision + 5))
    res = publish_poi_atomic(seeded, poi.id, POIPublishRequest(expected_revision=poi.data_revision))
    seeded.refresh(poi)
    assert poi.name == "Chợ Bến Thành" and res["catalog_version"] == poi.data_version
    published = seeded.scalars(select(POIVersion).where(POIVersion.poi_id == poi.id,
                                                          POIVersion.status == "published")).all()
    assert len(published) == 1
    event = seeded.scalars(select(CatalogOutboxEvent).where(CatalogOutboxEvent.aggregate_id == poi.id)).first()
    assert event.event_type == "PoiPublished" and event.status == "pending"


def test_publish_writes_only_the_fields_of_the_draft(seeded):
    kept = dict(description="Mô tả cũ", tags=["hẻm"], ticket_info="50.000 đ", source_attribution="OpenStreetMap contributors",
                opening_hours="08:00-17:00", structured_hours={"days": {"mon": []}}, aliases=["Tên khác"], source_url="https://example.test/a")
    poi = _poi(seeded, "Chợ", 10.7725, 106.6980, address="Lê Lợi", **kept)

    out = save_poi_draft(seeded, _draft_payload(poi, name="Chợ mới"))
    assert set(out["preview"]["diff"]) <= {"name", "h3_r9", "ward_code"}
    publish_poi_atomic(seeded, poi.id, POIPublishRequest(expected_revision=poi.data_revision))
    seeded.refresh(poi)
    assert poi.name == "Chợ mới"
    assert {name: getattr(poi, name) for name in kept} == kept

    empty = dict(description="", tags=[], ticket_info=None, source_attribution=None, opening_hours=None, structured_hours=None,
                 aliases=[], source_url=None)
    save_poi_draft(seeded, _draft_payload(poi, **empty))
    publish_poi_atomic(seeded, poi.id, POIPublishRequest(expected_revision=poi.data_revision))
    seeded.refresh(poi)
    assert {name: getattr(poi, name) for name in kept} == empty | {"structured_hours": {}}


def _queued(db, poi, *, status="pending", **values) -> Evidence:
    """A source from the official import: it proposes values, and only the moderation queue may apply them."""
    now = datetime.now(timezone.utc)
    row = Evidence(source_uri="https://example.org/nguon", source_type="official_website", target_type="poi", target_id=poi.id,
                   target_revision=poi.data_revision, fields_covered=sorted(values), proposed_values=values, verification_status=status,
                   observed_at=now - timedelta(days=2 if status == "pending" else 9), expires_at=now + timedelta(days=30))
    db.add(row)
    db.commit()
    return row


def _approve(client, db, row) -> None:
    response = client.patch(f"/api/admin/moderation/evidence/{row.id}", json={"action": "approve"}, headers=bearer_for(make_user(db, "admin")))
    assert response.status_code == 200, response.text


def test_publish_leaves_a_queued_price_for_the_moderation_queue(client, seeded):
    facts = dict(name="Bảo tàng Thử", address="1 Đường Thử", latitude=10.7725, longitude=106.698, category="cafe")
    poi = _poi(seeded, facts["name"], facts["latitude"], facts["longitude"], address=facts["address"], verification_status="verified",
               ticket_price_vnd=50_000)
    approved = _queued(seeded, poi, status="verified", ticket_price_vnd=50_000, **facts)
    queued = _queued(seeded, poi, ticket_price_vnd=30_000)

    publish_poi_atomic(seeded, poi.id, POIPublishRequest(expected_revision=poi.data_revision))
    assert (queued.verification_status, queued.reviewed_by) == ("pending", None)
    assert poi.verification_status == "verified"
    # Nothing about the place changed, so its approved source still stands and so does the price it states.
    assert approved.target_revision == queued.target_revision == poi.data_revision
    assert ExperienceRepository(seeded).price(poi).per_person_vnd == 50_000
    _approve(client, seeded, queued)
    assert ExperienceRepository(seeded).price(poi).per_person_vnd == 30_000


def test_publish_as_verified_does_not_count_a_queued_source(client, seeded):
    poi = _poi(seeded, "Quán Cũ", 10.7725, 106.6980, address="Gò Vấp", verification_status="community")
    queued = _queued(seeded, poi, name="Tên Khác Hẳn", address="9 Đường Khác", latitude=10.7725, longitude=106.698, category="cafe")

    out = publish_poi_atomic(seeded, poi.id, POIPublishRequest(expected_revision=poi.data_revision, verification_status="verified"))
    assert queued.verification_status == "pending" and out["verification_status"] == "community"
    assert (poi.name, ExperienceRepository(seeded).trust(poi)) == ("Quán Cũ", "community")
    _approve(client, seeded, queued)
    assert (poi.name, poi.address) == ("Tên Khác Hẳn", "9 Đường Khác")


def test_publishing_another_name_needs_the_approved_sources_again(seeded):
    poi = _poi(seeded, "Quán Cũ", 10.7725, 106.6980, address="1 Đường Thử", ticket_price_vnd=50_000)
    approved = _queued(seeded, poi, status="verified", ticket_price_vnd=50_000)
    save_poi_draft(seeded, _draft_payload(poi, name="Quán Khác"))
    publish_poi_atomic(seeded, poi.id, POIPublishRequest(expected_revision=poi.data_revision))
    assert approved.target_revision < poi.data_revision
    assert ExperienceRepository(seeded).price(poi).basis == "unknown"


def test_new_draft_poi_is_invisible_until_published(seeded):
    out = save_poi_draft(seeded, POIDraftCreateOrEditRequest(name="Quán mới", category="cafe",
                                                              latitude=10.7790, longitude=106.7010))
    assert all(i.id != out["poi_id"] for i in search_catalog_pois(seeded, page_size=100).items)
    publish_poi_atomic(seeded, out["poi_id"], POIPublishRequest(expected_revision=1))
    assert any(i.id == out["poi_id"] for i in search_catalog_pois(seeded, page_size=100).items)


def test_rollback_creates_a_new_version_instead_of_overwriting(seeded):
    poi = _poi(seeded, "Nhà hát", 10.7766, 106.7032, address="7 Công Trường Lam Sơn")
    save_poi_draft(seeded, _draft_payload(poi, name="Nhà hát Thành phố"))
    publish_poi_atomic(seeded, poi.id, POIPublishRequest(expected_revision=poi.data_revision))
    seeded.refresh(poi)
    before = seeded.scalars(select(POIVersion).where(POIVersion.poi_id == poi.id)).all()
    first_ver = min(v.version_number for v in before)
    result = rollback_poi_version(
        seeded, poi.id,
        POIRollbackRequest(target_version_number=first_ver, expected_revision=poi.data_revision, reason="wrong edit"),
    )
    after = seeded.scalars(select(POIVersion).where(POIVersion.poi_id == poi.id)).all()
    assert len(after) == len(before) + 1 and result["published_version"] > max(v.version_number for v in before)


def test_unverified_poi_with_no_evidence_is_never_scored_as_verified(seeded):
    poi = _poi(seeded, "Thiếu bằng chứng", 10.7770, 106.7000, address="1 A", verification_status="verified")
    result = compute_poi_quality_score(seeded, poi)
    assert result["operationally_verified"] is False and result["score"] <= 84.0
    assert "valid_evidence" in result["missing_fields"]
    out = publish_poi_atomic(seeded, poi.id, POIPublishRequest(expected_revision=1, verification_status="verified"))
    assert out["verification_status"] == "pending_review"


def test_outbox_marks_plans_stale_and_never_cancels_confirmed_bookings(seeded, sample_experience):
    poi = sample_experience.poi
    ent = create_poi_entrance(seeded, poi.id, EntranceInput(label="Cổng chính", latitude=10.7751, longitude=106.7001))
    now = datetime(2030, 10, 1, 2, 0, tzinfo=timezone.utc)
    slot = ExperienceSlot(experience_id=sample_experience.id, start_at=now, end_at=now.replace(hour=3),
                          capacity_total=10, available_reported=5, status="available")
    from tests.helpers import make_user

    user = make_user(seeded, "traveler")
    itin = Itinerary(group_size=2, budget_vnd=500_000, start_at=now, end_at=now.replace(hour=5), status="draft")
    seeded.add_all([slot, itin])
    seeded.flush()
    seeded.add(ItineraryStop(itinerary_id=itin.id, stop_type="poi_visit", poi_id=poi.id, entrance_id=ent.id,
                             stop_order=1, position=1, arrival_at=now, start_at=now, end_at=now,
                             departure_at=now, cost_vnd=0))
    booking = Booking(user_id=user.id, provider_id=sample_experience.provider_id, itinerary_id=itin.id,
                      experience_id=sample_experience.id, slot_id=slot.id, quantity=2, amount_vnd=200_000,
                      status="confirmed")
    seeded.add(booking)
    seeded.commit()

    first = process_pending_catalog_outbox(seeded)
    again = process_pending_catalog_outbox(seeded)
    seeded.refresh(booking)
    seeded.refresh(itin)
    assert first["processed_count"] >= 1 and again["processed_count"] == 0  # idempotent
    assert booking.status == "confirmed" and booking.id in first["preserved_confirmed_booking_ids"]
    assert itin.constraints.get("catalog_stale") is True


# --------------------------------------------------------------------------- import & dedup


def test_staging_import_is_idempotent_and_reports_missing_fields(seeded):
    req = StagingPackageImportRequest(
        source_name="osm-pilot",
        records=[
            StagingImportRecord(external_id="n1", name="Quán A", latitude=10.777, longitude=106.70, address="1 A"),
            StagingImportRecord(external_id="n2", name="Quán B", latitude=106.7, longitude=10.777),  # swapped
        ],
    )
    first = import_staging_package(seeded, req)
    second = import_staging_package(seeded, req)
    assert first["created_count"] == 2 and second["created_count"] == 0 and second["total_in_batch"] == 2
    flags = first["quality_summary"]["missing_field_counts"]
    assert flags["invalid_or_swapped_coordinates"] == 1 and flags["missing_opening_hours"] == 2


def test_dedup_scoring_distinguishes_branches_buildings_and_duplicates():
    cafe = {"name": "Highlands Coffee", "category": "cafe", "address": "10 Lê Lợi", "latitude": 10.7745, "longitude": 106.7000}
    dup = {"name": "Highlands Coffee", "category": "cafe", "address": "10 Le Loi", "latitude": 10.77452, "longitude": 106.70001}
    branch = {"name": "Highlands Coffee", "category": "cafe", "address": "88 Nguyễn Huệ", "latitude": 10.7746, "longitude": 106.7011}
    shop = {"name": "Tiệm sách Phương Nam", "category": "bookstore", "address": "10 Lê Lợi", "latitude": 10.77451, "longitude": 106.70001}
    assert score_poi_pair(cafe, dup)["classification"] == "likely_duplicate"
    assert score_poi_pair(cafe, branch)["classification"] == "distinct_branch"
    assert score_poi_pair(cafe, shop)["classification"] == "same_building_distinct"
    metrics = evaluate_labeled_duplicate_pairs([
        {"id": "dup", "poi_a": cafe, "poi_b": dup, "is_duplicate": True},
        {"id": "branch", "poi_a": cafe, "poi_b": branch, "is_duplicate": False},
        {"id": "shop", "poi_a": cafe, "poi_b": shop, "is_duplicate": False},
    ])
    assert metrics["precision"] == 1.0 and metrics["recall"] == 1.0 and metrics["f1"] == 1.0


def test_cross_ward_duplicates_are_found_and_merge_keeps_history(seeded, sample_experience):
    a = _poi(seeded, "Cà phê Ven Sông", 10.78449, 106.7000, category="cafe", address="5 Tôn Đức Thắng")
    b = _poi(seeded, "Ca phe Ven Song", 10.78455, 106.70002, category="cafe", address="5 Ton Duc Thang")
    rebuild_admin_h3_lookup(seeded)
    seeded.refresh(a)
    seeded.refresh(b)
    found = scan_cross_border_duplicates(seeded, DuplicateScanRequest(radius_m=100))
    assert found["candidates_created"] >= 1
    from app.models.entities import DuplicateCandidate

    cand = seeded.scalars(select(DuplicateCandidate)).first()
    assert cand.classification == "likely_duplicate"
    keep, drop = (a, b) if cand.poi_a_id == a.id else (b, a)
    out = decide_duplicate_candidate(seeded, cand.id, DuplicateDecisionRequest(decision="merge",
                                                                              canonical_poi_id=keep.id))
    assert out["status"] == "merged"
    seeded.refresh(drop)
    assert drop.catalog_status == "archived"
    assert resolve_poi_id_or_alias(seeded, drop.id)[0] == keep.id


# --------------------------------------------------------------------------- tasks, coverage, KPI


def test_overlapping_open_task_scopes_are_rejected(seeded):
    cell = lat_lon_to_cell(10.7770, 106.7000, 9)
    req = MapOpsTaskCreateRequest(title="Rà soát ô A", scope_type="h3_cluster", h3_cells=[cell])
    create_mapops_task(seeded, req)
    with pytest.raises(TaskScopeConflictError):
        create_mapops_task(seeded, MapOpsTaskCreateRequest(title="Trùng ô", scope_type="h3_cluster", h3_cells=[cell]))


def test_coverage_excludes_waterways_and_kpi_never_double_counts(seeded):
    for i in range(3):
        _poi(seeded, f"Same cell {i}", 10.7770, 106.7000)
    rebuild_admin_h3_lookup(seeded)
    cov = compute_spatial_coverage(seeded)
    assert cov["overall_deduplicated"]["eligible_r9_cells"] > 0
    assert cov["overall_deduplicated"]["valid_r9_cells"] == 1
    assert any(u["excluded_r9_cells"] > 0 for u in cov["units"])
    first = compute_mapops_kpi(seeded, period_key="2026-12")
    second = compute_mapops_kpi(seeded, period_key="2026-12")
    assert first["leaderboard"][0]["new_covered_cells_count"] == 1
    assert first["leaderboard"] == second["leaderboard"]


# --------------------------------------------------------------------------- HTTP layer


def test_public_catalog_endpoints_and_admin_routes_are_protected(client, seeded):
    from tests.helpers import bearer_for, make_user

    _poi(seeded, "Phở Hòa", 10.7770, 106.7000, category="food")
    assert client.get("/api/catalog/pois", params={"q": "pho"}).json()["total"] == 1
    assert client.get("/api/catalog/pois", params={"bbox": "bad"}).status_code == 422
    cells = client.get("/api/h3/cells", params={"zoom": 15}).json()
    assert cells["resolution"] == 9
    cell_id = lat_lon_to_cell(10.7770, 106.7000, 9)
    assert client.get(f"/api/h3/cells/{cell_id}").json()["cell"]["published_poi_count"] == 1
    assert client.get("/api/h3/cells/not-a-cell").status_code == 422
    assert client.get("/api/boundaries/geojson").json()["features"]

    assert client.get("/api/admin/geo-catalog/dashboard").status_code == 401
    traveler = make_user(seeded, "traveler")
    assert client.get("/api/admin/geo-catalog/dashboard", headers=bearer_for(traveler)).status_code == 403
    admin = make_user(seeded, "admin")
    dash = client.get("/api/admin/geo-catalog/dashboard", headers=bearer_for(admin))
    assert dash.status_code == 200 and dash.json()["poi_counts"]["total_published"] == 1
    csv_resp = client.get("/api/admin/geo-catalog/export.csv", headers=bearer_for(admin))
    assert csv_resp.status_code == 200 and csv_resp.text.startswith("catalog_version")


def test_provider_cannot_propose_changes_to_someone_elses_poi(client, seeded, sample_experience):
    from tests.helpers import bearer_for, make_user

    other = Provider(name="Other", status="simulated")
    seeded.add(other)
    seeded.commit()
    stranger = make_user(seeded, "provider", provider_id=other.id)
    owner = make_user(seeded, "provider", provider_id=sample_experience.provider_id)
    body = {"poi_id": sample_experience.poi_id, "proposed_changes": {"address": "1 Mới"},
            "source_uri": "https://example.test/evidence"}
    path = "/api/provider/geo-catalog/proposals"
    assert client.post(path, json=body, headers=bearer_for(stranger)).status_code == 403
    ok = client.post(path, json=body, headers=bearer_for(owner))
    assert ok.status_code == 200 and ok.json()["status"] == "pending_review"
    bad = {**body, "proposed_changes": {"verification_status": "verified"}}
    assert client.post(path, json=bad, headers=bearer_for(owner)).status_code == 422


def test_a_source_that_names_an_unknown_field_does_not_break_the_next_approval(client, seeded):
    poi = _poi(seeded, "Bảo tàng Thử", 10.7725, 106.698, address="1 Đường Thử", verification_status="verified")
    partner = _queued(seeded, poi, status="verified", bang_gia="20k")
    partner.proposed_values, partner.observed_at = None, datetime.now(timezone.utc) - timedelta(days=1)
    seeded.commit()
    _approve(client, seeded, _queued(seeded, poi, ticket_price_vnd=30_000))
    assert poi.ticket_price_vnd == 30_000
