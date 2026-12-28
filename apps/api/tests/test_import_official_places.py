import json
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
from geoalchemy2.elements import WKTElement
from sqlalchemy import event, func, select
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.types import APP_TIMEZONE, local_today
from app.models.entities import POI, AuditLog, Evidence
from app.models.insight_entities import PlaceInsight
from app.repositories.experience_repository import ExperienceRepository
from app.schemas.m5_planner import StructuredTripRequest
from app.schemas.place_insights import ROLE_CATEGORY
from app.services import evidence_service
from app.services.catalog_h3_geometry import lat_lon_to_cell
from app.services.evidence_service import REQUIRED_FIELDS, apply_proposed_values, utc_now
from app.services.m5.candidates import generate_m5_candidates
from scripts import import_official_places
from tests.helpers import bearer_for, make_user
from tests.test_import_insights import LAT, LNG, add_poi, north, point, poi_of
from tests.test_import_insights import run as import_story

VIEWED = local_today() - timedelta(days=1)
PLACE_URL, PRICE_URL = "https://example.org/lien-he", "https://example.org/gia-ve"


@pytest.fixture
def db_session(db_session):
    db_session.autoflush = False  # the application's session does not autoflush
    return db_session


@pytest.fixture
def community_poi(db_session) -> POI:
    import_story(db_session, point())
    return poi_of(db_session)


def fact(value, url: str = PLACE_URL, viewed_on: date = VIEWED) -> dict:
    return {"value": value, "source_url": url, "viewed_on": viewed_on.isoformat()}


def official(key: str = "ten-ngan", poi_id: str | None = None, **facts) -> dict:
    """Two sources: a contact page for the required fields and a price page."""
    base = {
        "name": fact("Quán Mây Tím"), "address": fact("5 Đường Thử"), "latitude": fact(north(30)), "longitude": fact(LNG),
        "category": fact("cafe"), "ticket_price_vnd": fact(30_000, PRICE_URL),
    }
    return {"key": key, "poi_id": poi_id, "facts": {name: value for name, value in (base | facts).items() if value}}


def raw(*places: dict) -> dict:
    return {"format": "official-places/1", "places": list(places or [official()])}


@pytest.fixture
def queue(db_session, monkeypatch, tmp_path, capsys):
    """Run the real command against the test database; returns (exit code, output)."""
    monkeypatch.setattr(import_official_places, "SessionLocal", sessionmaker(bind=db_session.get_bind(), autoflush=False))

    def call(data: dict, *options: str) -> tuple[int, str]:
        db_session.commit()
        path = tmp_path / "nguon.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        code = import_official_places.main([str(path), *options])
        db_session.expire_all()
        captured = capsys.readouterr()
        return code, captured.out + captured.err

    return call


@pytest.fixture
def review(client, db_session):
    """Decide on a queued item through the admin route."""
    headers = bearer_for(make_user(db_session, "admin"))

    def call(kind: str, item, action: str = "approve", status: int = 200) -> dict:
        response = client.patch(f"/api/admin/moderation/{kind}/{item.id}", json={"action": action}, headers=headers)
        assert response.status_code == status, response.text
        db_session.expire_all()
        return response.json()

    call.queue = lambda status="pending": client.get(f"/api/admin/moderation?status={status}", headers=headers).json()
    return call


def count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def sources(db) -> dict[str, Evidence]:
    return {row.source_uri: row for row in db.scalars(select(Evidence))}


def facts_of(poi: POI) -> dict:
    return {column.key: getattr(poi, column.key) for column in POI.__table__.columns if column.key != "geom"}


def test_import_only_queues(db_session, queue, community_poi):
    before = facts_of(community_poi)
    assert queue(raw())[0] == 0
    assert facts_of(community_poi) == before and count(db_session, POI) == 1
    rows = sources(db_session)
    assert rows.keys() == {PLACE_URL, PRICE_URL}  # facts from one page on one day are one source
    page, price = rows[PLACE_URL], rows[PRICE_URL]
    assert set(page.fields_covered) == REQUIRED_FIELDS["poi"] and page.proposed_values["address"] == "5 Đường Thử"
    assert price.fields_covered == ["ticket_price_vnd"] and price.proposed_values == {"ticket_price_vnd": 30_000}
    viewed = datetime.combine(VIEWED, time.min, APP_TIMEZONE)
    for row in rows.values():
        assert (row.verification_status, row.target_type, row.target_id) == ("pending", "poi", community_poi.id)
        assert (row.target_revision, row.verified_by, row.reviewed_by) == (community_poi.data_revision, None, None)
        stored = [value.replace(tzinfo=value.tzinfo or utc_now().tzinfo) for value in (row.observed_at, row.expires_at)]
        assert stored == [viewed, viewed + timedelta(days=90)]


def test_dry_run_writes_nothing(db_session, queue):
    code, out = queue(raw(), "--dry-run")
    assert code == 0 and "Chạy thử" in out
    assert (count(db_session, Evidence), count(db_session, POI)) == (0, 0)


def test_running_twice_adds_nothing(db_session, queue, review):
    queue(raw())
    after_first_run = (2, 1)
    for _ in range(2):  # while waiting, then after one approval and one rejection
        queue(raw())
        assert (count(db_session, Evidence), count(db_session, POI)) == after_first_run
        rows = sources(db_session)
        if rows[PLACE_URL].verification_status == "pending":
            review("evidence", rows[PLACE_URL])
            review("evidence", rows[PRICE_URL], "reject")
    assert sources(db_session)[PRICE_URL].verification_status == "rejected"


def test_unknown_place_waits_unseen_until_it_is_approved(client, db_session, queue, review, monkeypatch):
    monkeypatch.setattr(settings, "real_data_only", True)
    queue(raw())
    poi = db_session.scalar(select(POI))
    assert (poi.verification_status, poi.ticket_price_vnd, poi.h3_r9) == ("pending", None, lat_lon_to_cell(north(30), LNG, 9))
    assert client.get("/api/pois?scope=citywide").json() == []
    review("poi", poi, status=409)  # its sources are not approved yet
    for row in sources(db_session).values():
        review("evidence", row)
    assert client.get("/api/pois?scope=citywide").json() == []
    review("poi", poi)
    assert [(item["id"], item["trust"]) for item in client.get("/api/pois?scope=citywide").json()] == [(poi.id, "verified")]


def test_upgrade_keeps_the_same_place_and_its_story(client, db_session, queue, review, community_poi):
    poi_id, story = community_poi.id, db_session.scalar(select(PlaceInsight)).summary
    queue(raw())
    assert review.queue()["pois"] == []
    for row in sources(db_session).values():
        review("evidence", row)
        assert community_poi.verification_status == "community"
    waiting = review.queue()["pois"]  # every required field now has a source: ready for the last decision
    assert [(item["id"], item["status"]) for item in waiting] == [(poi_id, "community")]
    review("poi", community_poi)
    assert review.queue()["pois"] == []
    assert (community_poi.id, community_poi.verification_status) == (poi_id, "verified")
    assert (community_poi.ticket_price_vnd, community_poi.address) == (30_000, "5 Đường Thử")
    insight = db_session.scalar(select(PlaceInsight))
    assert (insight.poi_id, insight.summary, insight.active) == (poi_id, story, True)
    assert count(db_session, POI) == 1
    assert client.get(f"/api/pois/{poi_id}?scope=citywide").json()["trust"] == "verified"


def test_values_apply_only_when_a_person_approves(client, db_session, queue, review, community_poi):
    def price():
        return ExperienceRepository(db_session).price(community_poi).per_person_vnd

    def public() -> str:
        paths = (f"/api/pois/{community_poi.id}?scope=citywide", "/api/pois?scope=citywide", "/api/catalog/pois")
        responses = [client.get(path) for path in paths]
        assert all(response.status_code == 200 for response in responses)
        return "".join(response.text.split('"evaluated_at"')[0] for response in responses)

    before = public()
    queue(raw())
    price_before_approval = price()
    assert public() == before and "proposed_values" not in before
    traveler = bearer_for(make_user(db_session, "traveler"))
    row = sources(db_session)[PRICE_URL]
    assert client.patch(f"/api/admin/moderation/evidence/{row.id}", json={"action": "approve"}, headers=traveler).status_code == 403
    review("evidence", row)
    price_after_approval = price()
    assert price_before_approval is None and price_after_approval == 30_000
    after = public()
    assert "proposed_values" not in after and '"evidence_state":"verified"' not in after  # a price page alone proves no place
    log = db_session.scalar(select(AuditLog).where(AuditLog.action == "evidence.approve"))
    assert log.target_id == row.id and log.details["replaced"] == {"ticket_price_vnd": None}


def test_approving_one_source_keeps_the_others(db_session, queue, review, community_poi):
    older = add_source(db_session, community_poi)
    revision = community_poi.data_revision
    queue(raw())
    for row in sources(db_session).values():
        if row is not older:
            review("evidence", row)  # a changed name, address and position must not make the next one stale
    assert community_poi.data_revision == revision
    assert len(evidence_service.current_verified_evidence(db_session, "poi", community_poi.id, revision)) == 3


def add_source(db, poi: POI) -> Evidence:
    row = Evidence(
        source_uri="https://example.org/cu", source_type="official_website", target_type="poi", target_id=poi.id,
        target_revision=poi.data_revision, fields_covered=["name"], verification_status="verified",
        observed_at=utc_now() - timedelta(days=5), expires_at=utc_now() + timedelta(days=5),
    )
    db.add(row)
    db.commit()
    return row


def test_an_approved_source_is_not_applied_again(db_session, queue, review, community_poi):
    queue(raw())
    first = sources(db_session)[PRICE_URL]
    review("evidence", first)
    community_poi.ticket_price_vnd = 40_000
    db_session.commit()
    review("evidence", first)
    assert community_poi.ticket_price_vnd == 40_000


def test_moving_a_place_moves_its_cells(db_session, queue, review, community_poi):
    queue(raw(official(latitude=fact(north(900)), poi_id=community_poi.id)))
    review("evidence", sources(db_session)[PLACE_URL])
    assert community_poi.latitude == north(900) and community_poi.h3_r9 == lat_lon_to_cell(north(900), LNG, 9)
    assert community_poi.h3_r8 == lat_lon_to_cell(north(900), LNG, 8)


def test_approved_hours_win_over_older_structured_ones():
    poi = POI(opening_hours="08:00-10:00", structured_hours={"days": {"mon": []}}, ticket_price_vnd=50_000)
    apply_proposed_values(poi, Evidence(
        fields_covered=["opening_hours", "ticket_price_vnd"],
        proposed_values={"opening_hours": "09:00-17:00", "ticket_price_vnd": None, "description": "không được phép"},
    ))
    assert (poi.opening_hours, poi.structured_hours, poi.description) == ("09:00-17:00", {}, None)
    assert poi.ticket_price_vnd == 50_000  # "not stated" changes nothing


def test_two_places_with_the_same_name_are_reported_not_guessed(db_session):
    add_poi(db_session, meters=20)
    add_poi(db_session, meters=-20)
    data = import_official_places.OfficialFile.model_validate(raw(official(latitude=fact(LAT))))
    report = import_official_places.queue_places(db_session, data)
    db_session.commit()
    assert report.ambiguous == ["ten-ngan"] and count(db_session, Evidence) == 0
    assert count(db_session, POI) == 2


@pytest.mark.parametrize("change", [{"verification_status": "hidden"}, {"verification_status": "rejected"}, {"catalog_status": "archived"}])
def test_a_place_an_administrator_hid_is_reported(db_session, queue, community_poi, change):
    for name, value in change.items():
        setattr(community_poi, name, value)
    code, out = queue(raw())
    assert code == 0 and "ten-ngan" in out
    assert (count(db_session, Evidence), count(db_session, POI)) == (0, 1)


def test_rejecting_an_upgrade_keeps_the_visitor_story(client, db_session, queue, review, community_poi):
    queue(raw())
    before = facts_of(community_poi)
    for row in sources(db_session).values():
        review("evidence", row, "reject")
    assert facts_of(community_poi) == before and community_poi.verification_status == "community"
    assert review("poi", community_poi, "reject", status=409)["error"]["code"] == "COMMUNITY_PLACE_KEPT"
    assert community_poi.verification_status == "community"
    assert client.get(f"/api/pois/{community_poi.id}?scope=citywide").json()["trust"] == "community"


@pytest.mark.parametrize("next_bundle", [[point(name="Tên mới", summary="Câu mới.")], []])
def test_next_story_import_never_lowers_a_verified_place(db_session, queue, review, community_poi, next_bundle):
    poi = community_poi
    queue(raw())
    for row in sources(db_session).values():
        review("evidence", row)
    review("poi", poi)
    for day in (26, 27):
        import_story(db_session, *next_bundle, day=day, allow_shrink=True)
        assert (poi.verification_status, poi.catalog_status, poi.ticket_price_vnd) == ("verified", "published", 30_000)
        assert (poi.name, poi.address) == ("Quán Mây Tím", "5 Đường Thử")
        assert ExperienceRepository(db_session).trust(poi) == "verified"


def test_story_import_leaves_approved_facts_of_a_story_place(db_session, queue, review):
    """The approved hours equal the imported ones, so only the source says they are not the importer's to change."""
    import_story(db_session, point(hours_osm="08:00-17:00"))
    poi = poi_of(db_session)
    queue(raw(official(poi_id=poi.id, opening_hours=fact("08:00-17:00", PRICE_URL))))
    review("evidence", sources(db_session)[PRICE_URL])
    import_story(db_session, point(hours_osm="10:00-22:00", summary="Câu mới."), day=26)
    assert (poi.opening_hours, poi.description) == ("08:00-17:00", "Câu mới.")


def test_changed_place_needs_its_sources_again(db_session, queue, community_poi):
    queue(raw())
    community_poi.data_revision += 1  # an administrator edited a required field: the queued sources are stale
    queue(raw())
    assert sorted(row.target_revision for row in db_session.scalars(select(Evidence))) == [1, 1, 2, 2]


def test_queue_shows_proposed_beside_current(db_session, queue, review, community_poi):
    queue(raw())
    item = next(row for row in review.queue()["evidence"] if row["source_uri"] == PRICE_URL)
    assert item["target_name"] == "Quán Mây Tím" and item["expires_at"]
    assert (item["proposed_values"], item["current_values"]) == ({"ticket_price_vnd": 30_000}, {"ticket_price_vnd": None})


def test_a_fact_the_page_does_not_state_is_left_out(db_session, queue, community_poi):
    queue(raw(official(ticket_price_vnd=fact(None, PRICE_URL), opening_hours=fact(None))))
    rows = sources(db_session)
    assert rows.keys() == {PLACE_URL} and set(rows[PLACE_URL].proposed_values) == REQUIRED_FIELDS["poi"]


def test_hours_from_another_page_reach_the_place_of_a_story(db_session, queue, review, community_poi):
    key = db_session.scalar(select(PlaceInsight.source_key))
    hours = {"opening_hours": fact("T2, T4-CN 07:00-11:00") | {"source_type": "other"}}
    place = {"key": key, "insight_key": key, "note": "Nguồn khác ghi mở từ 6:00.", "facts": hours}
    code, out = queue(raw(place, {"key": "la", "insight_key": "chua-nhap", "facts": hours}))
    assert code == 0 and "Đưa 1 nguồn" in out and "la: chưa có lời kể" in out
    [shown] = review.queue()["evidence"]
    assert (shown["target_id"], shown["source_type"], shown["notes"]) == (community_poi.id, "other", "Nguồn khác ghi mở từ 6:00.")
    review("evidence", sources(db_session)[PLACE_URL])
    assert db_session.get(POI, community_poi.id).opening_hours == "T2, T4-CN 07:00-11:00"


def test_zero_is_free_only_when_the_source_says_so(db_session, queue, review, community_poi):
    queue(raw(official(ticket_price_vnd=fact(0, PRICE_URL))))
    review("evidence", sources(db_session)[PRICE_URL])
    assert ExperienceRepository(db_session).price(community_poi).basis == "free"


OLDER = local_today() - timedelta(days=40)


def price_sources(db, queue, poi: POI, *dated: tuple[int, str, date]) -> list[Evidence]:
    """Queue one price page per (price, hours, viewing date), oldest first."""
    for price, hours, viewed_on in dated:
        queue(raw(official(poi_id=poi.id, ticket_price_vnd=fact(price, PRICE_URL, viewed_on), opening_hours=fact(hours, PRICE_URL, viewed_on))))
    return list(db.scalars(select(Evidence).where(Evidence.source_uri == PRICE_URL).order_by(Evidence.observed_at)))


def test_an_older_source_never_replaces_a_newer_one(db_session, queue, review, community_poi):
    older, newer = price_sources(db_session, queue, community_poi, (50_000, "08:00-12:00", OLDER), (30_000, "09:00-17:00", VIEWED))
    review("evidence", newer)
    assert review("evidence", older, status=409)["error"]["code"] == "NEWER_SOURCE_APPROVED"
    assert (community_poi.ticket_price_vnd, community_poi.opening_hours, older.verification_status) == (30_000, "09:00-17:00", "pending")
    review("evidence", newer, "reject")
    review("evidence", older)  # nothing newer stands against it now
    assert ExperienceRepository(db_session).price(community_poi).per_person_vnd == 50_000


def test_an_older_source_waits_for_every_newer_one_still_approved(db_session, queue, review, community_poi):
    days = [local_today() - timedelta(days=n) for n in (40, 20, 1)]
    oldest, middle, latest = price_sources(db_session, queue, community_poi, *zip((50_000, 30_000, 20_000), ("08:00-12:00", "09:00-17:00", "10:00-18:00"), days))
    review("evidence", middle)
    review("evidence", latest)
    review("evidence", latest, "reject")  # the place still holds its values
    assert review("evidence", oldest, status=409)["error"]["code"] == "NEWER_SOURCE_APPROVED"
    assert (community_poi.ticket_price_vnd, oldest.verification_status) == (20_000, "pending")


def test_an_older_source_does_not_replace_a_newer_one_after_a_hand_edit(db_session, queue, review, community_poi):
    older, newer = price_sources(db_session, queue, community_poi, (30_000, "08:00-12:00", OLDER), (30_000, "09:00-17:00", VIEWED))
    review("evidence", newer)
    community_poi.opening_hours = "10:00-18:00"
    db_session.commit()
    assert review("evidence", older, status=409)["error"]["code"] == "NEWER_SOURCE_APPROVED"
    assert community_poi.opening_hours == "10:00-18:00"


def test_an_older_source_that_agrees_is_accepted(db_session, queue, review, community_poi):
    older, newer = price_sources(db_session, queue, community_poi, (30_000, "09:00-17:00", OLDER), (30_000, "09:00-17:00", VIEWED))
    review("evidence", newer)
    review("evidence", older)
    assert ExperienceRepository(db_session).price(community_poi).per_person_vnd == 30_000


def test_rejecting_the_latest_source_makes_its_values_unknown(client, db_session, queue, review, community_poi):
    older, newer = price_sources(db_session, queue, community_poi, (50_000, "08:00-12:00", OLDER), (30_000, "09:00-17:00", VIEWED))

    def public() -> tuple:
        place = client.get(f"/api/pois/{community_poi.id}?scope=citywide").json()
        return ExperienceRepository(db_session).price(community_poi).per_person_vnd, place["ticket_price_vnd"], place["opening_hours"]

    review("evidence", older)
    assert public() == (50_000, 50_000, "08:00-12:00")
    review("evidence", newer)
    assert public() == (30_000, 30_000, "09:00-17:00")
    review("evidence", newer, "reject")  # the older source is still approved, but it states other values
    assert public() == (None, None, None)


@pytest.mark.parametrize("action", ["reject", "hide"])
def test_hours_leave_with_their_only_source(client, db_session, queue, review, community_poi, action):
    [source] = price_sources(db_session, queue, community_poi, (30_000, "09:00-17:00", VIEWED))
    review("evidence", source)
    review("evidence", source, action)
    assert client.get(f"/api/pois/{community_poi.id}?scope=citywide").json()["opening_hours"] is None
    assert client.get("/api/catalog/pois").json()["items"][0]["opening_hours"] is None
    point_ = {"latitude": community_poi.latitude, "longitude": community_poi.longitude, "label": "Gốc"}
    request = StructuredTripRequest(origin=point_, destination=point_, start_at="2030-10-01T08:00:00+07:00",
                                    end_at="2030-10-01T15:00:00+07:00", group_size=2, budget_vnd=600_000)
    [node] = generate_m5_candidates(db_session, request)[0]
    assert (node.hours_known, node.source_url, node.verified_at) == (False, community_poi.source_url, None)


def test_a_place_with_a_story_cannot_be_rejected_while_it_waits(db_session, queue, review):
    queue(raw())
    import_story(db_session, point())
    poi = db_session.scalar(select(POI))
    assert poi.verification_status == "pending" and db_session.get(PlaceInsight, poi.id).active
    assert review("poi", poi, "reject", status=409)["error"]["code"] == "COMMUNITY_PLACE_KEPT"
    assert poi.verification_status == "pending"
    db_session.get(PlaceInsight, poi.id).active = False
    db_session.commit()
    review("poi", poi, "reject")


def test_a_price_source_does_not_lower_the_evidence_state(client, db_session, queue, review):
    poi = add_poi(db_session, verification_status="verified", source_url="https://example.org/x")

    def state() -> str:
        return client.get("/api/catalog/pois").json()["items"][0]["evidence_state"]

    assert state() == "verified"
    queue(raw(official(poi_id=poi.id)))
    review("evidence", sources(db_session)[PRICE_URL])
    assert state() == "verified"


def test_public_place_shows_the_approved_price_instead_of_the_old_text(client, db_session, queue, review, community_poi):
    community_poi.ticket_info = "Vé 60.000 đồng/người"
    queue(raw())

    def public() -> tuple:
        place = client.get(f"/api/pois/{community_poi.id}?scope=citywide").json()
        return place["ticket_price_vnd"], place["ticket_info"]

    assert public() == (None, "Vé 60.000 đồng/người")
    source = sources(db_session)[PRICE_URL]
    review("evidence", source)
    assert public() == (30_000, None)
    source.expires_at = utc_now() - timedelta(minutes=1)
    db_session.commit()
    assert public() == (None, None)


def test_a_lapsed_price_does_not_bring_back_old_fee_texts(client, db_session, queue, review, community_poi):
    community_poi.details = {
        "fee": "Vé 60.000đ", "phone": "1900", "venue_facts": {"fee_note": "Vé 60.000đ", "public_admission_fee_vnd": 60_000},
        "source_candidate": {"source_fields": {"price_vnd": 60_000, "note": "Có mái che", "drink:coffee": "yes"}},
    }
    queue(raw())

    def details() -> dict:
        return client.get(f"/api/pois/{community_poi.id}?scope=citywide").json()["details"]

    assert details() == community_poi.details  # no structured price yet: the texts are all there is
    source = sources(db_session)[PRICE_URL]
    review("evidence", source)
    source.expires_at = utc_now() - timedelta(minutes=1)
    db_session.commit()
    assert details() == {"phone": "1900", "venue_facts": {}, "source_candidate": {"source_fields": {"note": "Có mái che", "drink:coffee": "yes"}}}


def test_prices_without_a_current_source_cost_no_query_per_place(client, db_session):
    places = [add_poi(db_session, name=f"Điểm {n}", stable_key=f"k{n}", verification_status="community") for n in range(6)]

    def queries() -> int:
        seen = []

        def record(*args) -> None:
            seen.append(args[2])

        engine = db_session.get_bind()
        db_session.expire_all()
        event.listen(engine, "before_cursor_execute", record)
        try:
            assert len(client.get("/api/pois?scope=citywide").json()) == 6
        finally:
            event.remove(engine, "before_cursor_execute", record)
        return len(seen)

    without_prices = queries()
    for poi in places:
        poi.ticket_price_vnd = 30_000
    db_session.commit()
    assert queries() == without_prices


def test_known_categories_are_those_of_the_portal():
    text = (Path(__file__).resolve().parents[2] / "portal/src/lib/catalog.ts").read_text(encoding="utf-8")
    keys = re.findall(r"^\s+'?([a-z-]+)'?: '|, '?([a-z-]+)'?: '", text.split("PLACE_CATEGORIES")[1].split("}")[0], re.M)
    assert {a or b for a, b in keys} | set(ROLE_CATEGORY.values()) == import_official_places.CATEGORIES


FUTURE, OLD = local_today() + timedelta(days=1), local_today() - timedelta(days=90)
BAD = {
    "http://…": official(ticket_price_vnd=fact(30_000, "http://example.org/gia-ve")),
    "javascript": official(ticket_price_vnd=fact(30_000, "javascript:alert(1)//https://example.org")),
    "mật khẩu trong link": official(ticket_price_vnd=fact(30_000, "https://a:b@example.org/")),
    "khoảng trắng trong link": official(ticket_price_vnd=fact(30_000, "https://example.org/a b")),
    "giá âm": official(ticket_price_vnd=fact(-1)),
    "giá là chữ": official(ticket_price_vnd=fact("30000")),
    "ngày xem ở tương lai": official(ticket_price_vnd=fact(30_000, viewed_on=FUTURE)),
    "ngày xem đã quá hạn": official(ticket_price_vnd=fact(30_000, viewed_on=OLD)),
    "trường lạ": official(rating=fact(5)),
    "danh mục lạ": official(category=fact("cafee")),
    "ngoài thành phố": official(latitude=fact(21.0)),
    "vĩ độ và kinh độ khác nguồn": official(latitude=fact(LAT, PRICE_URL)),
    "thiếu trường khi không có poi_id": official(address=None),
    "không có thông tin nào": official(poi_id="p", **dict.fromkeys([*REQUIRED_FIELDS["poi"], "ticket_price_vnd"])),
    "poi_id không tồn tại": official(poi_id="khong-co"),
    "mã trùng": official(key="tot"),
    "hai cách chỉ một điểm": official(poi_id="p") | {"insight_key": "k"},
    "loại nguồn lạ": official(ticket_price_vnd=fact(30_000) | {"source_type": "google"}),
}


@pytest.mark.parametrize("bad", BAD)
def test_bad_file_is_refused_before_writing(db_session, queue, bad):
    code, out = queue(raw(official(key="tot"), BAD[bad]))
    assert code != 0 and "ghi gì" in out
    assert (count(db_session, Evidence), count(db_session, POI)) == (0, 0)


def test_another_format_is_refused(db_session, queue):
    assert queue(raw() | {"format": "official-places/2"})[0] != 0
    assert count(db_session, Evidence) == 0


def test_admin_unit_follows_an_approved_move(db_session, queue, review, community_poi, monkeypatch):
    seen = []

    class Unit:
        admin_unit_id, ward_code, boundary_version, boundary_ambiguous = None, "99999", "v-thu", False

    def assign(db, lat, lng):
        seen.append((lat, lng))
        return Unit

    monkeypatch.setattr("app.api.routes.admin.assign_point_to_admin_unit", assign)
    queue(raw())
    review("evidence", sources(db_session)[PRICE_URL])
    assert seen == []
    review("evidence", sources(db_session)[PLACE_URL])
    assert seen == [(north(30), LNG)] and community_poi.ward_code == "99999"


def test_simulated_place_can_be_upgraded_too(db_session, queue, review):
    old = add_poi(db_session)
    db_session.add(POI(name="Nơi khác", latitude=LAT, longitude=LNG + 0.05, category="food", verification_status="community",
                       geom=WKTElement(f"POINT({LNG + 0.05} {LAT})", srid=4326)))
    queue(raw())
    review("evidence", sources(db_session)[PLACE_URL])
    assert [item["id"] for item in review.queue()["pois"]] == [old.id]
    source = sources(db_session)[PLACE_URL]
    source.expires_at = utc_now() - timedelta(minutes=1)
    db_session.commit()
    assert review.queue()["pois"] == []
