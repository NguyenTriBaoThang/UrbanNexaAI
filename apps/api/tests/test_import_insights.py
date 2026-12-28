import importlib.util
import io
import json
import math
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from geoalchemy2.elements import WKTElement
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.models.entities import POI
from app.models.insight_entities import PlaceInsight
from app.schemas.place_insights import InsightBundle
from app.services.catalog_dedup import merge_pois_preserving_history
from app.services.place_insights import DIET_NOTE
from scripts import import_insights
from scripts.import_insights import import_bundle

LAT, LNG = 10.8, 106.68


@pytest.fixture
def db_session(db_session):
    db_session.autoflush = False  # the application's session does not autoflush
    return db_session


def north(meters: float) -> float:
    return LAT + math.degrees(meters / 6_371_008.8)


def point(**over) -> dict:
    return {
        "key": "g_1", "name": "Quán Mây Tím", "lat": LAT, "lng": LNG, "address": None,
        "position": {"source": "osm", "ref": "node/1", "license": "ODbL-1.0"}, "area": "govap", "roles": ["an_trua"],
        "labels": {"ai:mot_minh": "ke"}, "summary": "Quán nhỏ, bàn gỗ, có mái che.", "tips": ["Đi trước giờ trưa."],
        "cautions": [], "people_count": 4, "latest_month": "2026-11", "hours_osm": None, "diet_note": None,
    } | over


def bundle(*points: dict, day: int = 25) -> InsightBundle:
    return InsightBundle.model_validate(raw(*points, day=day))


def raw(*points: dict, day: int = 25) -> dict:
    return {"format": "saigon-insights-v1", "generated_at": f"2026-12-{day}T10:00:00+07:00", "points": list(points)}


def far(n: int, **over) -> dict:
    """A point with its own name, one kilometre from the next."""
    return point(key=f"g_{n}", name=f"Tiệm {'abcdefghijklmnop'[n] * 6}", lat=north(1000 * n), **over)


def add_poi(db, *, meters: float = 0, **over) -> POI:
    lat = north(meters)
    values = {"name": "Quán Mây Tím", "description": "Mô tả cũ", "category": "food", "address": "", "verification_status": "simulated"}
    poi = POI(latitude=lat, longitude=LNG, geom=WKTElement(f"POINT({LNG} {lat})", srid=4326), **(values | over))
    db.add(poi)
    db.commit()
    return poi


def run(db, *points: dict, day: int = 25, **options):
    report = import_bundle(db, bundle(*points, day=day), **options)
    db.commit()
    db.expire_all()
    return report


def counts(report) -> tuple[int, int, int, int]:
    return report.created, report.updated, report.unchanged, report.withdrawn


def insight(db, key: str = "g_1") -> PlaceInsight:
    return db.scalar(select(PlaceInsight).where(PlaceInsight.source_key == key))


def poi_of(db, key: str = "g_1") -> POI:
    return db.get(POI, insight(db, key).poi_id)


def total(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_new_place_columns(db_session):
    run(db_session, point(hours_osm="Mo-Su 08:00-11:30, 13:00-20:00", roles=["ca_phe", "nhau"]))
    poi = poi_of(db_session)
    assert (poi.stable_key, poi.verification_status, poi.catalog_status) == ("insight:g_1", "community", "published")
    assert (poi.description, poi.district, poi.category) == (point()["summary"], "Gò Vấp", "cafe")
    assert poi.address == "Gò Vấp"  # the column is NOT NULL and the bundle has no address
    assert poi.opening_hours == "Mo-Su 08:00-11:30, 13:00-20:00"
    assert poi.source_attribution == "OpenStreetMap contributors (ODbL-1.0)"
    assert poi.h3_r8 and poi.h3_r9
    assert insight(db_session).created_poi and insight(db_session).active


def test_import_twice_changes_nothing(db_session):
    assert counts(run(db_session, far(1), far(2))) == (2, 0, 0, 0)
    before = insight(db_session).updated_at
    again = bundle(far(1), far(2)).model_copy(update={"generated_at": bundle().generated_at.replace(year=2027)})
    assert counts(import_bundle(db_session, again)) == (0, 0, 2, 0)
    assert not db_session.dirty and not db_session.new
    assert insight(db_session).updated_at == before


def test_changed_point_updates_its_own_place(db_session):
    run(db_session, point())
    report = run(db_session, point(name="Quán Mây Tím Mới", lat=north(500), summary="Đã dời chỗ.", people_count=5))
    poi = poi_of(db_session)
    assert counts(report) == (0, 1, 0, 0)
    assert (poi.name, poi.description, poi.latitude) == ("Quán Mây Tím Mới", "Đã dời chỗ.", north(500))
    assert insight(db_session).people_count == 5


@pytest.mark.parametrize("status", ["verified", "simulated", "pending", "hidden"])
def test_existing_place_keeps_its_own_fields(db_session, status):
    old = add_poi(db_session, verification_status=status)
    assert counts(run(db_session, point(name="Quán mây tím"))) == (1, 0, 0, 0)
    run(db_session, point(name="Quán mây tím", summary="Câu mới."))
    assert insight(db_session).poi_id == old.id and not insight(db_session).created_poi
    assert (old.name, old.description, old.verification_status) == ("Quán Mây Tím", "Mô tả cũ", status)
    run(db_session, allow_shrink=True)
    assert not insight(db_session).active and old.catalog_status == "published"


def test_two_branches_300m_apart_stay_separate(db_session):
    report = run(db_session, point(), point(key="g_2", lat=north(300)))
    assert report.skipped == []
    assert insight(db_session).poi_id != insight(db_session, "g_2").poi_id


def test_same_name_130m_apart_is_one_place(db_session):
    old = add_poi(db_session, meters=130)
    run(db_session, point())
    assert insight(db_session).poi_id == old.id


def test_different_street_numbers_are_two_branches(db_session):
    old = add_poi(db_session, meters=50, address="12 Đường Thử")
    run(db_session, point(address="98 Đường Thử"))
    assert insight(db_session).poi_id != old.id


def test_names_without_latin_letters_do_not_match_each_other(db_session):
    old = add_poi(db_session, meters=100, name="花园")
    run(db_session, point(name="月亮"))
    assert insight(db_session).poi_id != old.id


def test_ambiguous_match_is_skipped(db_session):
    add_poi(db_session, meters=20)
    add_poi(db_session, meters=-20)
    report = run(db_session, point())
    assert report.skipped == ["g_1"] and counts(report) == (0, 0, 0, 0)
    assert (total(db_session, POI), total(db_session, PlaceInsight)) == (2, 0)


def test_two_points_on_one_place_keep_the_first(db_session):
    old = add_poi(db_session)
    for _ in range(2):  # the second run must not flip to the other key
        assert run(db_session, point(), point(key="g_2")).skipped == ["g_2"]
        assert insight(db_session).poi_id == old.id and insight(db_session, "g_2") is None


def test_two_new_points_for_the_same_place_create_one(db_session):
    assert run(db_session, point(), point(key="g_2", lat=north(10))).skipped == ["g_2"]
    assert total(db_session, POI) == 1


def test_new_key_takes_over_a_withdrawn_insight(db_session):
    old = add_poi(db_session)
    run(db_session, point())
    run(db_session, allow_shrink=True)
    assert counts(run(db_session, point(key="g_2"))) == (0, 1, 0, 0)
    assert insight(db_session, "g_2").poi_id == old.id and insight(db_session, "g_2").active


def test_new_key_takes_over_an_active_place(db_session):
    run(db_session, point())
    before = poi_of(db_session)
    report = run(db_session, point(key="g_2"))  # 1 of 1 keys changed: not a shrink
    assert counts(report) == (0, 1, 0, 0) and report.skipped == []
    row = insight(db_session, "g_2")
    assert (row.poi_id, row.active, row.created_poi) == (before.id, True, True)
    assert before.catalog_status == "published"
    assert (total(db_session, POI), total(db_session, PlaceInsight)) == (1, 1)
    assert counts(run(db_session, point(key="g_2"))) == (0, 0, 1, 0)


def test_new_key_reopens_a_withdrawn_place(db_session):
    run(db_session, point())
    before = poi_of(db_session).id
    run(db_session, allow_shrink=True)
    assert counts(run(db_session, point(key="g_2"))) == (0, 1, 0, 0)
    assert poi_of(db_session, "g_2").id == before and poi_of(db_session, "g_2").catalog_status == "published"
    assert total(db_session, POI) == 1


def test_new_key_does_not_reopen_a_place_the_admin_archived(db_session):
    run(db_session, point())
    poi_of(db_session).catalog_status = "archived"
    db_session.commit()
    for _ in range(2):
        assert run(db_session, point(key="g_2")).skipped == ["g_2"]
        assert total(db_session, POI) == 1 and poi_of(db_session, "g_2").catalog_status == "archived"


def test_returning_and_new_key_on_the_same_place(db_session):
    run(db_session, point())
    run(db_session, allow_shrink=True)
    assert run(db_session, point(), point(key="g_2")).skipped == ["g_2"]
    assert total(db_session, POI) == 1 and poi_of(db_session).catalog_status == "published"


def test_moved_and_new_key_on_the_same_place(db_session):
    run(db_session, point())
    assert run(db_session, point(lat=north(900)), point(key="g_2", lat=north(900))).skipped == ["g_2"]
    assert total(db_session, POI) == 1


def test_missing_point_is_archived_then_restored(db_session):
    run(db_session, point())
    assert counts(run(db_session, allow_shrink=True)) == (0, 0, 0, 1)
    assert poi_of(db_session).catalog_status == "archived" and not insight(db_session).active
    assert counts(run(db_session, allow_shrink=True)) == (0, 0, 0, 0)
    assert counts(run(db_session, point())) == (0, 1, 0, 0)
    assert poi_of(db_session).catalog_status == "published" and insight(db_session).active


def test_place_verified_while_withdrawn_is_reopened(db_session):
    run(db_session, point())
    run(db_session, allow_shrink=True)
    poi_of(db_session).verification_status = "verified"
    db_session.commit()
    assert counts(run(db_session, point())) == (0, 1, 0, 0)
    assert (poi_of(db_session).catalog_status, poi_of(db_session).verification_status) == ("published", "verified")


def test_verified_place_archived_by_admin_while_withdrawn_stays_archived(db_session):
    run(db_session, point())
    poi_of(db_session).verification_status = "verified"
    run(db_session, allow_shrink=True)
    poi_of(db_session).catalog_status = "archived"
    db_session.commit()
    assert run(db_session, point()).skipped == ["g_1"]
    assert poi_of(db_session).catalog_status == "archived"


def test_admin_edits_survive(db_session):
    run(db_session, point(hours_osm="Mo-Su 08:00-20:00"))
    poi = poi_of(db_session)
    poi.opening_hours, poi.address = "9 giờ đến 21 giờ", "7 Đường Thử"
    db_session.commit()
    assert counts(run(db_session, point(hours_osm="Mo-Su 08:00-20:00"))) == (0, 0, 1, 0)
    changed = point(hours_osm="Mo-Su 10:00-20:00", address="99 Đường Khác", summary="Câu mới.")
    assert counts(run(db_session, changed)) == (0, 1, 0, 0)
    assert (poi.opening_hours, poi.address, poi.description) == ("9 giờ đến 21 giờ", "7 Đường Thử", "Câu mới.")
    assert insight(db_session).poi_values["address"] == "Gò Vấp"  # not written, so still seen as edited next time
    assert counts(run(db_session, changed)) == (0, 0, 1, 0)
    assert poi.address == "7 Đường Thử"


def test_place_verified_for_a_while_follows_the_bundle_again(db_session):
    run(db_session, point())
    poi = poi_of(db_session)
    poi.verification_status = "verified"
    db_session.commit()
    run(db_session, point(summary="Câu mới.", address="99 Đường Khác"))
    assert poi.description == point()["summary"]
    poi.verification_status = "community"
    db_session.commit()
    run(db_session, point(summary="Câu mới.", address="99 Đường Khác"))
    assert (poi.description, poi.address) == ("Câu mới.", "99 Đường Khác")


def test_position_moved_by_admin_stays_as_a_whole(db_session):
    run(db_session, point())
    poi = poi_of(db_session)
    poi.latitude = north(40)
    before = (poi.latitude, poi.longitude, poi.h3_r9)
    db_session.commit()
    run(db_session, point(lat=north(900), lng=LNG + 0.01))
    assert (poi.latitude, poi.longitude, poi.h3_r9) == before


def test_evidence_fields_bump_the_revision_once(db_session):
    run(db_session, point())
    poi = poi_of(db_session)
    poi.ward_code = "cu"
    db_session.commit()
    run(db_session, point(summary="Câu mới."))
    assert (poi.data_revision, poi.ward_code) == (1, "cu")
    old_cell = poi.h3_r9
    run(db_session, point(summary="Câu mới.", name="Tên khác", lat=north(900), roles=["ca_phe"]))
    assert (poi.data_revision, poi.ward_code, poi.admin_unit_id) == (2, None, None)
    assert poi.h3_r9 != old_cell and poi.category == "cafe"


def test_place_hidden_by_admin_stays_hidden(db_session):
    run(db_session, point())
    poi_of(db_session).catalog_status = "archived"
    assert run(db_session, point(summary="Câu mới.")).skipped == ["g_1"]
    assert poi_of(db_session).catalog_status == "archived"
    # Leaving the bundle and coming back must not undo the admin's choice either.
    run(db_session, allow_shrink=True)
    assert run(db_session, point()).skipped == ["g_1"]
    assert poi_of(db_session).catalog_status == "archived"


def test_place_hidden_by_status_stays_hidden(db_session):
    run(db_session, point())
    poi_of(db_session).verification_status = "hidden"
    assert run(db_session, point(summary="Câu mới.")).skipped == ["g_1"]
    run(db_session, allow_shrink=True)
    assert run(db_session, point()).skipped == ["g_1"]
    assert poi_of(db_session).verification_status == "hidden"
    assert poi_of(db_session).description == point()["summary"]


def test_insight_follows_admin_merge(db_session):
    run(db_session, point())
    duplicate = poi_of(db_session)
    canonical = add_poi(db_session, meters=400, name="Quán Chính", verification_status="verified")
    merge_pois_preserving_history(db_session, canonical_poi_id=canonical.id, duplicate_poi_id=duplicate.id, reason="thử")
    assert counts(run(db_session, point())) == (0, 1, 0, 0)
    assert insight(db_session).poi_id == canonical.id and not insight(db_session).created_poi
    assert duplicate.catalog_status == "archived"
    assert counts(run(db_session, point())) == (0, 0, 1, 0)
    run(db_session, allow_shrink=True)
    assert canonical.catalog_status == "published"


def test_merge_into_a_place_with_its_own_insight_is_skipped(db_session):
    run(db_session, far(1), far(2))
    first, second = poi_of(db_session).id, poi_of(db_session, "g_2").id
    merge_pois_preserving_history(db_session, canonical_poi_id=first, duplicate_poi_id=second, reason="thử")
    assert run(db_session, far(1), far(2)).skipped == ["g_2"]
    assert insight(db_session).poi_id == first and insight(db_session, "g_2").poi_id == second


def merge(db, duplicate: str, kept: str) -> None:
    merge_pois_preserving_history(db, canonical_poi_id=kept, duplicate_poi_id=duplicate, reason="thử")


@pytest.mark.parametrize("state", ["just merged", "insight already moved", "withdrawn before the merge"])
def test_new_key_follows_a_merged_place(db_session, state):
    run(db_session, point())
    duplicate = poi_of(db_session)
    kept = add_poi(db_session, meters=400, name="Quán Chính", verification_status="verified")
    if state == "withdrawn before the merge":
        run(db_session, allow_shrink=True)
    merge(db_session, duplicate.id, kept.id)
    if state == "insight already moved":
        run(db_session, point())
    assert counts(run(db_session, point(key="g_2"))) == (0, 1, 0, 0)
    row = insight(db_session, "g_2")
    assert (row.poi_id, row.active, row.created_poi) == (kept.id, True, False)
    assert (total(db_session, POI), total(db_session, PlaceInsight)) == (2, 1)
    assert (duplicate.catalog_status, kept.catalog_status, kept.name) == ("archived", "published", "Quán Chính")
    assert counts(run(db_session, point(key="g_2"))) == (0, 0, 1, 0)


def test_new_point_attaches_to_the_kept_place_without_any_earlier_insight(db_session):
    duplicate, kept = add_poi(db_session), add_poi(db_session, meters=400, name="Quán Chính")
    merge(db_session, duplicate.id, kept.id)
    assert counts(run(db_session, point())) == (1, 0, 0, 0)
    assert insight(db_session).poi_id == kept.id and total(db_session, POI) == 2


def test_new_point_does_not_undo_a_kept_place_the_admin_archived(db_session):
    duplicate, kept = add_poi(db_session), add_poi(db_session, meters=400, name="Quán Chính")
    merge(db_session, duplicate.id, kept.id)
    kept.catalog_status = "archived"
    db_session.commit()
    assert run(db_session, point()).skipped == ["g_1"]
    assert total(db_session, POI) == 2 and kept.catalog_status == "archived"


def test_merged_point_takes_over_when_the_kept_key_leaves(db_session):
    run(db_session, far(1), far(2))
    kept, duplicate = poi_of(db_session), poi_of(db_session, "g_2")
    merge(db_session, duplicate.id, kept.id)
    name, latitude = kept.name, kept.latitude
    changed = far(2, summary="Câu mới.")
    assert counts(run(db_session, changed)) == (0, 1, 0, 0)
    row = insight(db_session, "g_2")
    assert (row.poi_id, row.active, row.created_poi) == (kept.id, True, True)
    assert insight(db_session) is None and total(db_session, PlaceInsight) == 1
    assert (kept.catalog_status, duplicate.catalog_status) == ("published", "archived")
    # The admin chose the kept place: its identity stays, only the story text follows.
    assert (kept.name, kept.latitude, kept.description) == (name, latitude, "Câu mới.")
    assert counts(run(db_session, changed)) == (0, 0, 1, 0)
    # A renamed key at the merged-away spot must not move the kept place either.
    assert counts(run(db_session, changed | {"key": "g_3"})) == (0, 1, 0, 0)
    assert (kept.name, kept.latitude) == (name, latitude) and total(db_session, POI) == 2
    run(db_session, allow_shrink=True)
    assert kept.catalog_status == "archived"


def test_new_key_at_a_merged_spot_does_not_move_an_imported_kept_place(db_session):
    run(db_session, far(1), far(2))
    kept = poi_of(db_session)
    merge(db_session, poi_of(db_session, "g_2").id, kept.id)
    name, latitude = kept.name, kept.latitude
    assert counts(run(db_session, far(2) | {"key": "g_3"})) == (0, 1, 0, 0)  # neither old key counts as withdrawn
    assert total(db_session, PlaceInsight) == 1
    assert insight(db_session, "g_3").poi_id == kept.id and total(db_session, POI) == 2
    assert (kept.name, kept.latitude, kept.catalog_status) == (name, latitude, "published")


def test_big_shrink_stops(db_session):
    points = [far(n) for n in range(10)]
    run(db_session, *points)
    with pytest.raises(ValueError):
        run(db_session, *points[:7])
    db_session.rollback()
    assert db_session.scalar(select(func.count()).where(PlaceInsight.active)) == 10
    assert run(db_session, *points[:8]).withdrawn == 2  # exactly 20% is allowed


def test_older_bundle_is_refused(db_session):
    run(db_session, *map(far, range(6)), day=20)
    run(db_session, *map(far, range(5)), day=22)  # a withdrawal is the only change
    with pytest.raises(ValueError, match="--allow-older"):
        import_bundle(db_session, bundle(*map(far, range(6)), day=21))
    assert not db_session.dirty and not db_session.new
    assert not insight(db_session, "g_5").active
    assert counts(run(db_session, *map(far, range(5)), day=22)) == (0, 0, 5, 0)  # the same bundle again
    assert counts(run(db_session, *map(far, range(6)), day=21, allow_older=True)) == (0, 1, 5, 0)
    assert insight(db_session, "g_5").active


def _roll_back_0035(db):
    """Downgrade and upgrade 0035 on the test database, as the real migration would."""
    path = Path(import_insights.__file__).parents[1] / "migrations/versions/0035_place_insights.py"
    spec = importlib.util.spec_from_file_location("m0035", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    db.commit()
    with Operations.context(MigrationContext.configure(db.connection())):
        module.downgrade()
        db.commit()
        statuses = {poi.stable_key: poi.catalog_status for poi in db.scalars(select(POI).execution_options(populate_existing=True))}
    with Operations.context(MigrationContext.configure(db.connection())):
        module.upgrade()
        db.commit()
    PlaceInsight.__table__.drop(db.connection())  # 0037 comes back after 0035 and completes the table
    PlaceInsight.__table__.create(db.connection())
    db.commit()
    db.expunge_all()
    return statuses


def test_rollback_archives_imported_places_and_a_new_import_takes_them_back(db_session):
    run(db_session, *map(far, range(1, 6)))
    add_poi(db_session, stable_key="osm:1")
    poi_of(db_session, "g_2").verification_status = "verified"
    poi_of(db_session, "g_3").verification_status = "hidden"
    poi_of(db_session, "g_4").description = "Quản trị viên đã sửa"
    ids = {key: insight(db_session, key).poi_id for key in ("g_1", "g_2", "g_3", "g_4")}

    assert _roll_back_0035(db_session) == {
        "osm:1": "published", "insight:g_1": "archived", "insight:g_2": "published", "insight:g_3": "archived",
        "insight:g_4": "archived", "insight:g_5": "archived",
    }
    report = run(db_session, *map(far, range(1, 6)))
    assert counts(report) == (4, 0, 0, 0) and set(report.reasons) == {"g_3"}
    assert insight(db_session, "g_3") is None and db_session.get(POI, ids["g_3"]).catalog_status == "archived"
    for key in ("g_1", "g_2", "g_4"):
        assert insight(db_session, key).poi_id == ids[key] and insight(db_session, key).created_poi
        assert poi_of(db_session, key).catalog_status == "published"
    assert poi_of(db_session, "g_2").verification_status == "verified"

    run(db_session, *(far(n, summary="Câu mới.") for n in range(1, 6)))
    assert poi_of(db_session, "g_1").description == "Câu mới."
    assert poi_of(db_session, "g_4").description == "Quản trị viên đã sửa"
    run(db_session, *map(far, range(2, 6)), allow_shrink=True)
    assert db_session.get(POI, ids["g_1"]).catalog_status == "archived"  # it is the import's place again


def test_import_takes_back_its_own_place_over_a_lookalike(db_session):
    run(db_session, point())
    own = poi_of(db_session).id
    db_session.delete(insight(db_session))
    add_poi(db_session, meters=20)
    run(db_session, point())
    assert insight(db_session).poi_id == own and insight(db_session).created_poi


def test_skipped_points_are_not_withdrawn(db_session):
    run(db_session, point())
    poi_of(db_session).catalog_status = "archived"
    report = run(db_session, point())
    assert report.withdrawn == 0 and insight(db_session).active


def test_place_verified_later_is_not_downgraded(db_session):
    run(db_session, point())
    poi_of(db_session).verification_status = "verified"
    run(db_session, point(name="Tên khác"))
    assert (poi_of(db_session).verification_status, poi_of(db_session).name) == ("verified", "Quán Mây Tím")
    run(db_session, allow_shrink=True)
    assert (poi_of(db_session).verification_status, poi_of(db_session).catalog_status) == ("verified", "published")


@pytest.mark.parametrize("over", [
    {"summary": "Gọi 0901 234 567 để giữ bàn."}, {"tips": ["Xem www.quan.vn"]}, {"summary": "Quán được 4,8 sao."},
    {"summary": "Nhiều người khen trên Facebook."}, {"author": "x"}, {"lat": 21.0}, {"labels": {"ai:nguoi_ngoai_hanh_tinh": "ke"}},
    {"labels": {"an:chay": "ke"}}, {"labels": {"an:chay": "suy"}, "diet_note": DIET_NOTE}, {"position": {"source": "gmaps", "ref": "x", "license": ""}},
    {"summary": "Thấy trên TRIPADVISOR."}, {"cautions": ["Hỏi @quan_thu"]}, {"name": "Quán 0901.234.567"}, {"summary": "Quán ★ ngon"},
    {"address": "12 Đường Thử, 0901-234-567"}, {"address": "x" * 301}, {"name": "x" * 181}, {"hours_osm": "x" * 201},
    {"name": "  "}, {"summary": ""}, {"tips": [" "]}, {"cautions": ["\n"]}, {"tips": ["a", "b", "c", "d"]}, {"summary": "a\x00b"},
    {"area": "saohoa"}, {"roles": ["phi_hanh"]}, {"roles": []}, {"latest_month": "2026-13"}, {"people_count": 0},
    {"people_count": "4"}, {"lat": float("nan")}, {"diet_note": "Tự ghi."}, {"labels": {"ai:mot_minh": "chac"}}, {"key": "g_1"},
    {"key": "x" * 113}, {"position": {"source": "osm", "ref": "https://quan.vn", "license": "ODbL-1.0"}},
    {"position": {"source": "osm", "ref": "a" * 32, "license": "ODbL-1.0"}},
    {"position": {"source": "overture", "ref": "node/1", "license": "CDLA-Permissive-2.0"}},
    {"hours_osm": "Gọi trước khi đến"}, {"hours_osm": "Mo-Su 0901 234 567"}, {"hours_osm": "www.quan.vn"}, {"hours_osm": "Mo-Su 08:00-20:00 \"facebook\""},
    {"roles": ["an_khuya"]}, {"latest_month": "2027-01"},
])
def test_bad_point_stops_everything(over):
    with pytest.raises(ValidationError):
        bundle(point(), point(**({"key": "g_2"} | over)))


@pytest.mark.parametrize("over", [
    {"summary": "Mở từ 7 giờ, hẻm 12/34, khoảng 45.000 đồng."}, {"name": "Quán Vozone"},
    {"labels": {"an:chay": "ke"}, "diet_note": DIET_NOTE}, {"address": "12 Đường Facebook"}, {"roles": ["an_vat"]},
    {"hours_osm": "Mo-Fr,PH 08:00-11:30,13:00-20:00; Sa off"}, {"hours_osm": "24/7"}, {"latest_month": "2026-12"},
    {"position": {"source": "overture", "ref": "01234567-89ab-cdef-0123-456789abcdef", "license": "CDLA-Permissive-2.0"}},
])
def test_valid_point_passes(over):
    bundle(point(**over))


def summary_ok(text: str) -> bool:
    try:
        bundle(point(summary=text))
        return True
    except ValidationError:
        return False


@pytest.mark.parametrize("text", [
    "0901 234 567", "0901.234.567", "0901-234-567", "+84 901 234 567", "028 3822 1234", "(028) 38221234", "1900 1234",
    "19001234", "0 9 0 1 2 3 4 5 6 7", "0901234567", "84901234567", "+84 (0)901 234 567", "0901 - 234 - 567", "0901/234/567",
    "09.01.23.45.67", "1900-1234", "1800 545 415", "0901234567-0907654321", "0901 234 567 2 chi nhánh", "０９０１ ２３４ ５６７",
    "0901\u200b234\u200b567", "1.0901234567",
    "maps.app.goo.gl/x", "goo.gl/maps/x", "g.page/quan", "linktr.ee/x", "quan.info", "quán.vn", "zalo.me/x", "quan.lau/x", "a@b",
    "4.8/5", "4,8 trên 5", "5 sao", "8,5/10", "GoogleMaps", "Tik Tok", "fb", "Face\u200bbook", "You Tube", "tiktoker", "Voz",
])
def test_blocked_text(text):
    assert not summary_ok(f"Quán {text} nhé") and not summary_ok(text)


@pytest.mark.parametrize("text", [
    "Mở 08:00-11:30, 13:00-20:00", "Ngày 02/09/2026 - 05/09/2026", "Đi xe 08, 19, 45, 104", "Giá 180000 đồng", "Nhà xây 1900-1910",
    "hẻm 012/34/56/78", "35.000 - 45.000 - 120.000 đồng", "Ngày 02-09-2026 05-09-2026", "Ngày 02.09.2026 - 05.09.2026",
    "Khoảng 120.090.000 - 150.000.000 đồng", "Giá 18000000 đồng", "Ở TP.HCM/Thủ Đức", "Ngon.Có chỗ ngồi", "Đá.ly to", "Ngày 4/5",
    "Quán Vozone",
])
def test_allowed_text(text):
    assert summary_ok(text)


@pytest.fixture
def command(db_session, monkeypatch, tmp_path, capsys):
    """Run the real command against the test database; returns (exit code, output)."""
    db_session.commit()
    monkeypatch.setattr(import_insights, "SessionLocal", sessionmaker(bind=db_session.get_bind(), autoflush=False))

    def call(data, *options, stdin=False):
        content = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        path = tmp_path / "goi.json"
        path.write_bytes(content)
        if stdin:
            monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(content), encoding="ascii"))
        code = import_insights.main(["-" if stdin else str(path), *options])
        captured = capsys.readouterr()
        return code, captured.out + captured.err

    return call


def test_command_dry_run_writes_nothing(db_session, command):
    code, output = command(raw(point()), "--dry-run")
    assert code == 0 and "Thêm 1" in output
    assert (total(db_session, POI), total(db_session, PlaceInsight)) == (0, 0)


def test_command_reads_a_file_or_stdin(db_session, command):
    assert command(raw(point()))[0] == 0
    assert poi_of(db_session).name == "Quán Mây Tím"
    db_session.commit()
    assert command(raw(point(summary="Câu mới.")), stdin=True)[0] == 0
    db_session.expire_all()
    assert insight(db_session).summary == "Câu mới."


def test_command_errors_never_show_the_text(db_session, command):
    code, output = command(raw(point(), point(key="g_2", summary="Bí mật gọi 0901 234 567", tips=["Bí mật www.quan.vn"])))
    assert code != 0 and total(db_session, POI) == 0
    assert "g_2" in output and "summary" in output and "tips" in output
    assert "Bí mật" not in output and "0901" not in output
    code, output = command(raw(point(key="Bí mật lạ", **{"Bí mật trường": 1})))
    assert code != 0 and "Bí mật" not in output
    code, output = command(b'{"points": ["Bi mat"')
    assert code != 0 and "Bi mat" not in output and "Traceback" not in output


def test_command_reports_a_big_shrink(db_session, command):
    command(raw(far(1), far(2)))
    assert command(raw(far(1)))[0] != 0
    assert command(raw(far(1)), "--allow-shrink")[0] == 0
    db_session.expire_all()
    assert not insight(db_session, "g_2").active


def test_command_refuses_an_older_bundle(db_session, command):
    command(raw(point(), day=22))
    code, output = command(raw(point(summary="Câu cũ."), day=21))
    assert code != 0 and "Chưa ghi gì" in output and "cũ hơn" in output and "--allow-older" in output
    db_session.expire_all()
    assert insight(db_session).summary == point()["summary"]
    assert command(raw(point(summary="Câu cũ."), day=21), "--allow-older")[0] == 0


def test_command_rolls_back_on_failure_midway(db_session, command, monkeypatch):
    real, calls = import_insights.spatial_columns, []

    def failing(*args):
        calls.append(args)
        if len(calls) > 1:
            raise RuntimeError("hỏng giữa chừng")
        return real(*args)

    monkeypatch.setattr(import_insights, "spatial_columns", failing)
    with pytest.raises(RuntimeError):
        command(raw(far(1), far(2)))
    assert (total(db_session, POI), total(db_session, PlaceInsight)) == (0, 0)


def test_command_gives_a_reason_for_each_skip(db_session, command):
    add_poi(db_session, meters=20)
    add_poi(db_session, meters=-20)
    command(raw(far(1)))
    db_session.expire_all()
    poi_of(db_session).catalog_status = "archived"
    db_session.commit()
    code, output = command(raw(far(1), point(key="g_2"), far(3), point(key="g_4", name="Tiệm dddddd", lat=north(3000))))
    lines = {line.split(":")[0].strip(): line for line in output.splitlines() if ":" in line}
    assert code == 0
    assert "quản trị viên" in lines["g_1"] and "nhiều" in lines["g_2"] and "đã có" in lines["g_4"]


def test_command_returning_and_new_key_make_no_twin(db_session, command):
    command(raw(point()))
    command(raw(), "--allow-shrink")
    code, output = command(raw(point(), point(key="g_2")))
    assert code == 0 and "bỏ qua 1" in output
    assert total(db_session, POI) == 1


def test_command_big_shrink_undoes_the_rest(db_session, command):
    command(raw(far(1), far(2)))
    assert command(raw(far(1, summary="Câu mới.")))[0] != 0
    db_session.expire_all()
    assert insight(db_session).summary == point()["summary"]
