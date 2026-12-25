import io
import json
import math

import pytest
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


def north(meters: float) -> float:
    return LAT + math.degrees(meters / 6_371_008.8)


def point(**over) -> dict:
    return {
        "key": "g_1", "name": "Quán Mây Tím", "lat": LAT, "lng": LNG, "address": None,
        "position": {"source": "osm", "ref": "node/1", "license": "ODbL-1.0"}, "area": "govap", "roles": ["an_trua"],
        "labels": {"ai:mot_minh": "ke"}, "summary": "Quán nhỏ, bàn gỗ, có mái che.", "tips": ["Đi trước giờ trưa."],
        "cautions": [], "people_count": 4, "latest_month": "2026-11", "hours_osm": None, "diet_note": None,
    } | over


def bundle(*points: dict) -> InsightBundle:
    return InsightBundle.model_validate(raw(*points))


def raw(*points: dict) -> dict:
    return {"format": "saigon-insights-v1", "generated_at": "2026-12-25T10:00:00+07:00", "points": list(points)}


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


def run(db, *points: dict, **options):
    report = import_bundle(db, bundle(*points), **options)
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


def test_renamed_key_takes_over_a_withdrawn_insight(db_session):
    old = add_poi(db_session)
    run(db_session, point())
    run(db_session, allow_shrink=True)
    assert counts(run(db_session, point(key="g_2"))) == (1, 0, 0, 0)
    assert insight(db_session, "g_2").poi_id == old.id and insight(db_session, "g_2").active


def test_missing_point_is_archived_then_restored(db_session):
    run(db_session, point())
    assert counts(run(db_session, allow_shrink=True)) == (0, 0, 0, 1)
    assert poi_of(db_session).catalog_status == "archived" and not insight(db_session).active
    assert counts(run(db_session, allow_shrink=True)) == (0, 0, 0, 0)
    assert counts(run(db_session, point())) == (0, 1, 0, 0)
    assert poi_of(db_session).catalog_status == "published" and insight(db_session).active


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


def test_big_shrink_stops(db_session):
    points = [far(n) for n in range(10)]
    run(db_session, *points)
    with pytest.raises(ValueError):
        run(db_session, *points[:7])
    assert db_session.scalar(select(func.count()).where(PlaceInsight.active)) == 10
    assert run(db_session, *points[:8]).withdrawn == 2  # exactly 20% is allowed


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
])
def test_bad_point_stops_everything(over):
    with pytest.raises(ValidationError):
        bundle(point(), point(**({"key": "g_2"} | over)))


@pytest.mark.parametrize("over", [
    {"summary": "Mở từ 7 giờ, hẻm 12/34, khoảng 45.000 đồng."}, {"name": "Quán Vozone"},
    {"labels": {"an:chay": "ke"}, "diet_note": DIET_NOTE}, {"address": "12 Đường Facebook"}, {"roles": ["an_khuya"]},
])
def test_valid_point_passes(over):
    bundle(point(**over))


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
    assert code == 0 and "1" in output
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


def test_command_rolls_back_on_failure_midway(db_session, command, monkeypatch):
    real, calls = import_insights.lat_lon_to_cell, []

    def failing(*args):
        calls.append(args)
        if len(calls) > 2:
            raise RuntimeError("hỏng giữa chừng")
        return real(*args)

    monkeypatch.setattr(import_insights, "lat_lon_to_cell", failing)
    with pytest.raises(RuntimeError):
        command(raw(far(1), far(2)))
    assert (total(db_session, POI), total(db_session, PlaceInsight)) == (0, 0)
