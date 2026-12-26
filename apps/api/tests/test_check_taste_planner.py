"""The acceptance command must notice the plans it is meant to refuse."""

from datetime import date, datetime, timedelta, timezone

from app.models.entities import Evidence
from app.services.m5 import verifier
from scripts.check_taste_planner import SAMPLES, failures, next_saturday, run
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

    now = datetime.now(timezone.utc)
    source = Evidence(
        id="ev-check", source_uri="https://example.com", source_type="official", target_type="poi", target_id=verified_poi.id,
        target_revision=verified_poi.data_revision, verification_status="verified", fields_covered=["name"],
        observed_at=now - timedelta(days=1), expires_at=now + timedelta(days=1),
    )
    db_session.add(source)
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
