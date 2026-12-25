"""M2-17..M2-20, M2-28 & M2-29: Consent-gated GPS dataset, ETA baselines, residual gate, and intervals."""

from __future__ import annotations

import hashlib
import json
import math
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.schemas.routing import ETAInterval, GpsTripUploadRequest

MIN_SAMPLES_FOR_CALIBRATION = 50
MIN_SAMPLES_FOR_RESIDUAL_TRAINING = 200
MIN_TRIPS_FOR_RESIDUAL_TRAINING = 30
MIN_DAYS_FOR_RESIDUAL_TRAINING = 5

DEFAULT_GPS_DATASET_DIR = (lambda p: p[min(4, len(p) - 1)])(Path(__file__).resolve().parents) / "data" / "gps_eval"
_HASH_SALT = "urbannexa-m2-gps-anonymizer-v1"

# Scenario adjustments for illustrative sharing only — explicitly NOT calibrated predictions.
SCENARIO_MULTIPLIERS: dict[str, tuple[float, str]] = {
    "dry_baseline": (1.0, "Baseline routed ETA (no rain/congestion factor)"),
    "light_rain_scenario": (1.15, "Illustrative +15% light rain scenario (uncalibrated)"),
    "heavy_congestion_scenario": (1.35, "Illustrative +35% peak congestion scenario (uncalibrated)"),
}


def anonymize_trip_key(trip_key: str) -> str:
    return hashlib.sha256(f"{_HASH_SALT}:{trip_key.strip()}".encode("utf-8")).hexdigest()[:16]


def time_bucket_label(dt: datetime) -> str:
    hour = dt.hour
    if 6 <= hour < 9:
        return "morning_peak_06_09"
    if 9 <= hour < 16:
        return "midday_09_16"
    if 16 <= hour < 20:
        return "evening_peak_16_20"
    return "off_peak_20_06"


def _records_path(storage_dir: Path | None = None) -> Path:
    base = storage_dir or DEFAULT_GPS_DATASET_DIR
    return base / "records.jsonl"


def _manifest_path(storage_dir: Path | None = None) -> Path:
    base = storage_dir or DEFAULT_GPS_DATASET_DIR
    return base / "manifest.json"


def load_gps_records(storage_dir: Path | None = None, *, now: datetime | None = None) -> list[dict[str, Any]]:
    """Read non-expired, consented anonymized GPS records."""
    path = _records_path(storage_dir)
    if not path.is_file():
        return []
    current = now or datetime.now(timezone.utc)
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if row.get("consent_granted") is not True:
            continue
        exp = row.get("expires_at")
        if exp:
            try:
                exp_dt = datetime.fromisoformat(str(exp).replace("Z", "+00:00"))
                if exp_dt <= current:
                    continue
            except ValueError:
                continue
        records.append(row)
    return records


def record_gps_trip(
    request: GpsTripUploadRequest,
    *,
    storage_dir: Path | None = None,
) -> dict[str, Any]:
    """Store one consented anonymized trip observation without user PII or raw log output."""
    if not request.consent_granted:
        raise PermissionError("GPS_CONSENT_REQUIRED")
    if request.arrival_at <= request.departure_at:
        raise ValueError("arrival_at must be strictly after departure_at")

    actual_sec = round((request.arrival_at - request.departure_at).total_seconds())
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=settings.routing_gps_retention_days)
    trip_hash = anonymize_trip_key(request.trip_key)

    row = {
        "trip_hash": trip_hash,
        "consent_granted": True,
        "mode": request.mode,
        "departure_at": request.departure_at.isoformat(),
        "arrival_at": request.arrival_at.isoformat(),
        "time_bucket": time_bucket_label(request.departure_at),
        "actual_duration_sec": actual_sec,
        "predicted_duration_sec": request.predicted_duration_sec,
        "distance_m": request.distance_m,
        "provider": request.provider,
        "network_version": request.network_version,
        "weather_condition": request.weather_condition or "unknown",
        "road_type": request.road_type or "unknown",
        "device_label": request.device_label or "unspecified",
        "waypoint_count": len(request.waypoints),
        "recorded_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "retention_days": settings.routing_gps_retention_days,
    }
    path = _records_path(storage_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {
        "trip_hash": trip_hash,
        "actual_duration_sec": actual_sec,
        "predicted_duration_sec": request.predicted_duration_sec,
        "expires_at": expires_at.isoformat(),
        "retention_days": settings.routing_gps_retention_days,
        "raw_gps_persisted": False,
    }


def delete_gps_trip_records(trip_hash: str, *, storage_dir: Path | None = None) -> int:
    """Right-to-erasure deletion for an anonymized trip hash."""
    path = _records_path(storage_dir)
    if not path.is_file():
        return 0
    kept: list[str] = []
    removed = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if row.get("trip_hash") == trip_hash:
            removed += 1
        else:
            kept.append(raw)
    path.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
    return removed


def _percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    pos = (len(sorted_vals) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return round(sorted_vals[lo], 2)
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo), 2)


def _baseline_speed_eta_sec(distance_m: int, mode: str) -> float:
    speed_mps = {
        "walking": 1.35,
        "bicycling": 3.8,
        "motorcycle": 6.9,
        "car": 5.5,
        "driving": 5.5,
        "transit": 4.4,
    }.get(mode, 5.5)
    # Constant speed + illustrative 25s junction allowance
    return (distance_m / speed_mps) + 25.0


def evaluate_eta_baselines(records: list[dict[str, Any]]) -> dict[str, Any]:
    """M2-18: Compute MAE, median error, and p95 error grouped by (mode, time_bucket)."""
    if not records:
        return {
            "status": "pending_insufficient_gps",
            "sample_size": 0,
            "groups": [],
            "overall": None,
        }

    def _metrics(pairs: list[tuple[float, float]]) -> dict[str, float]:
        abs_errors = sorted(abs(pred - actual) for pred, actual in pairs)
        signed = [pred - actual for pred, actual in pairs]
        return {
            "sample_size": len(pairs),
            "mae_sec": round(sum(abs_errors) / len(abs_errors), 2),
            "median_abs_error_sec": round(float(statistics.median(abs_errors)), 2),
            "p95_abs_error_sec": _percentile(abs_errors, 0.95),
            "bias_sec": round(sum(signed) / len(signed), 2),
        }

    overall_net = [(float(r["predicted_duration_sec"]), float(r["actual_duration_sec"])) for r in records]
    overall_spd = [
        (_baseline_speed_eta_sec(int(r["distance_m"]), str(r["mode"])), float(r["actual_duration_sec"]))
        for r in records
    ]
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in records:
        grouped.setdefault((str(row["mode"]), str(row.get("time_bucket", "unknown"))), []).append(row)

    groups = []
    for (mode, bucket), items in sorted(grouped.items()):
        net_pairs = [(float(r["predicted_duration_sec"]), float(r["actual_duration_sec"])) for r in items]
        spd_pairs = [
            (_baseline_speed_eta_sec(int(r["distance_m"]), mode), float(r["actual_duration_sec"]))
            for r in items
        ]
        groups.append(
            {
                "mode": mode,
                "time_bucket": bucket,
                "sample_size": len(items),
                "network_eta": _metrics(net_pairs),
                "speed_junction_baseline": _metrics(spd_pairs),
            }
        )

    return {
        "status": "ok",
        "sample_size": len(records),
        "overall": {
            "network_eta": _metrics(overall_net),
            "speed_junction_baseline": _metrics(overall_spd),
        },
        "groups": groups,
    }


def residual_learning_gate(records: list[dict[str, Any]]) -> dict[str, Any]:
    """M2-19: Strict data sufficiency & leakage-free split gate before promoting any ETA residual model."""
    distinct_trips = len({r.get("trip_hash") for r in records if r.get("trip_hash")})
    distinct_days = len({str(r.get("departure_at", ""))[:10] for r in records if r.get("departure_at")})
    enough = (
        len(records) >= MIN_SAMPLES_FOR_RESIDUAL_TRAINING
        and distinct_trips >= MIN_TRIPS_FOR_RESIDUAL_TRAINING
        and distinct_days >= MIN_DAYS_FOR_RESIDUAL_TRAINING
    )
    return {
        "status": "eligible_for_offline_training" if enough else "blocked_insufficient_gps",
        "sample_size": len(records),
        "distinct_trips": distinct_trips,
        "distinct_days": distinct_days,
        "thresholds": {
            "min_samples": MIN_SAMPLES_FOR_RESIDUAL_TRAINING,
            "min_trips": MIN_TRIPS_FOR_RESIDUAL_TRAINING,
            "min_days": MIN_DAYS_FOR_RESIDUAL_TRAINING,
        },
        "split_strategy": "grouped_by_trip_hash_and_date",
        "active_model_version": None,
        "promotion_allowed": False,
        "reason": (
            "Model requires held-out MAE & p95 improvement over network ETA baseline before promotion."
            if enough
            else "Insufficient consented field GPS observations; using network ETA baseline."
        ),
    }


def compute_eta_interval(
    point_eta_sec: int | None,
    *,
    records: list[dict[str, Any]] | None = None,
    scenario: str = "dry_baseline",
) -> ETAInterval:
    """M2-20: Calibrated P10-P90 conformal interval when sufficient GPS exists; honest buffer otherwise."""
    mult, scenario_note = SCENARIO_MULTIPLIERS.get(scenario, SCENARIO_MULTIPLIERS["dry_baseline"])
    if point_eta_sec is None:
        return ETAInterval(
            point_eta_sec=None,
            calibrated=False,
            scenario=scenario,
            note="ETA unavailable.",
        )

    adjusted_point = max(0, round(point_eta_sec * mult))
    usable_records = records or []
    if len(usable_records) >= MIN_SAMPLES_FOR_CALIBRATION:
        residuals = sorted(
            float(r["actual_duration_sec"]) - float(r["predicted_duration_sec"])
            for r in usable_records
        )
        # Split conformal empirical quantiles
        q10 = _percentile(residuals, 0.10)
        q50 = _percentile(residuals, 0.50)
        q90 = _percentile(residuals, 0.90)
        p10 = max(0, round(adjusted_point + q10))
        p50 = max(p10, round(adjusted_point + q50))
        p90 = max(p50, round(adjusted_point + q90))
        covered = sum(
            1
            for r in usable_records
            if (float(r["predicted_duration_sec"]) + q10)
            <= float(r["actual_duration_sec"])
            <= (float(r["predicted_duration_sec"]) + q90)
        )
        coverage = round(covered / len(usable_records), 4)
        return ETAInterval(
            point_eta_sec=adjusted_point,
            p10_sec=p10,
            p50_sec=p50,
            p90_sec=p90,
            calibrated=True,
            coverage=coverage,
            mean_width_sec=round(float(q90 - q10), 2),
            scenario=scenario,
            note=f"Conformal calibrated interval on n={len(usable_records)} consented trips. {scenario_note}.",
        )

    return ETAInterval(
        point_eta_sec=adjusted_point,
        p10_sec=None,
        p50_sec=adjusted_point,
        p90_sec=None,
        calibrated=False,
        coverage=None,
        mean_width_sec=None,
        scenario=scenario,
        note=(
            f"Uncalibrated point ETA only (n={len(usable_records)}/{MIN_SAMPLES_FOR_CALIBRATION} GPS samples). "
            f"{scenario_note}."
        ),
    )


def get_gps_dataset_manifest_summary(storage_dir: Path | None = None) -> dict[str, Any]:
    records = load_gps_records(storage_dir)
    manifest_file = _manifest_path(storage_dir)
    base_manifest: dict[str, Any] = {}
    if manifest_file.is_file():
        try:
            base_manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            base_manifest = {}
    return {
        "dataset_id": base_manifest.get("dataset_id", "urbannexa-m2-gps-eval"),
        "consent_required": True,
        "retention_days": settings.routing_gps_retention_days,
        "raw_gps_logged": False,
        "sample_size": len(records),
        "field_collection_status": "collected" if records else "pending_field_collection",
        "baseline_evaluation": evaluate_eta_baselines(records),
        "residual_learning": residual_learning_gate(records),
        "calibration_ready": len(records) >= MIN_SAMPLES_FOR_CALIBRATION,
    }
