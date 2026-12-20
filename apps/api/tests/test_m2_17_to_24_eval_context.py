"""Tests for M2-17..M2-24: GPS dataset, ETA metrics/gates, conformal intervals, context, P2 scaffolds, telemetry."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.schemas.routing import EVEstimateRequest, GpsTripUploadRequest
from app.services.routing_context import estimate_ev_trip, fetch_routing_context, get_road_trip_corridor
from app.services.routing_gps_eval import (
    compute_eta_interval,
    delete_gps_trip_records,
    evaluate_eta_baselines,
    load_gps_records,
    record_gps_trip,
    residual_learning_gate,
)
from app.services.routing_registry import routing_telemetry
from tests.helpers import bearer_for, make_user


def test_m2_17_gps_dataset_consent_anonymization_retention_and_erasure(tmp_path):
    bad = GpsTripUploadRequest(
        trip_key="my-secret-trip-id",
        consent_granted=False,
        mode="motorcycle",
        departure_at="2026-12-19T08:00:00+07:00",
        arrival_at="2026-12-19T08:12:00+07:00",
        predicted_duration_sec=600,
        distance_m=3200,
        provider="goong_directions_v2",
    )
    try:
        record_gps_trip(bad, storage_dir=tmp_path)
        raise AssertionError("Expected consent error")
    except PermissionError as exc:
        assert "GPS_CONSENT_REQUIRED" in str(exc)

    good = bad.model_copy(update={"consent_granted": True, "waypoints": [(106.6999, 10.7799)]})
    saved = record_gps_trip(good, storage_dir=tmp_path)
    assert saved["trip_hash"] != "my-secret-trip-id"
    assert saved["raw_gps_persisted"] is False
    loaded = load_gps_records(tmp_path)
    assert len(loaded) == 1 and loaded[0]["actual_duration_sec"] == 720
    # After retention window -> excluded automatically
    future = datetime.now(timezone.utc) + timedelta(days=45)
    assert load_gps_records(tmp_path, now=future) == []
    # Right-to-erasure deletion
    assert delete_gps_trip_records(saved["trip_hash"], storage_dir=tmp_path) == 1
    assert load_gps_records(tmp_path) == []


def test_m2_18_to_m2_20_eta_baselines_residual_gate_and_conformal_interval():
    assert evaluate_eta_baselines([])["status"] == "pending_insufficient_gps"
    assert residual_learning_gate([])["promotion_allowed"] is False

    uncalibrated = compute_eta_interval(300, records=[], scenario="light_rain_scenario")
    assert uncalibrated.calibrated is False
    assert uncalibrated.p10_sec is None and uncalibrated.p90_sec is None
    assert uncalibrated.point_eta_sec == 345

    synthetic_test_rows = [
        {
            "trip_hash": f"t{i % 35}",
            "mode": "motorcycle",
            "departure_at": f"2026-12-{(i % 6) + 1:02d}T08:30:00+07:00",
            "time_bucket": "morning_peak_06_09",
            "predicted_duration_sec": 300,
            "actual_duration_sec": 300 + (i % 60) - 20,
            "distance_m": 2000,
        }
        for i in range(60)
    ]
    eval_res = evaluate_eta_baselines(synthetic_test_rows)
    assert eval_res["status"] == "ok" and eval_res["sample_size"] == 60
    assert eval_res["overall"]["network_eta"]["p95_abs_error_sec"] >= eval_res["overall"]["network_eta"]["median_abs_error_sec"]

    gate = residual_learning_gate(synthetic_test_rows)
    assert gate["status"] == "blocked_insufficient_gps"
    assert gate["promotion_allowed"] is False

    cal = compute_eta_interval(300, records=synthetic_test_rows, scenario="dry_baseline")
    assert cal.calibrated is True
    assert cal.p10_sec <= cal.p50_sec <= cal.p90_sec
    assert cal.coverage is not None and cal.coverage >= 0.70


def test_m2_21_to_m2_24_context_honesty_conditional_extensions_and_telemetry(client, db_session):
    ctx = fetch_routing_context(10.7799, 106.6999)
    assert ctx.traffic["status"] == "unknown"
    assert ctx.is_realtime is False

    corridor = get_road_trip_corridor()
    assert corridor["corridor_id"] == "hcmc-dalat-ql20"
    assert corridor["pilot_accepted"] is False and corridor["enabled_for_production"] is False
    assert corridor["total_chainage_km"] > 200

    ev = estimate_ev_trip(EVEstimateRequest(distance_m=300_000, battery_kwh=60, current_soc_pct=80))
    assert ev["data_sufficient"] is False
    assert ev["live_charger_status_supported"] is False
    assert ev["stations"] == []

    routing_telemetry.record_call("goong_directions_v2", duration_ms=120.5, ok=True)
    ops_hdr = bearer_for(make_user(db_session, "admin"))
    traveler_hdr = bearer_for(make_user(db_session, "traveler"))
    assert client.get("/api/routing/telemetry", headers=traveler_hdr).status_code == 403
    tel = client.get("/api/routing/telemetry", headers=ops_hdr)
    assert tel.status_code == 200
    assert tel.json()["providers"]["goong_directions_v2"]["requests"] == 1
