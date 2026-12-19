"""M2-31 reproducible measurement exporter.

Exports:
- docs/baselines/artifacts/m2_routes.csv
- docs/baselines/artifacts/m2_eta_metrics.csv
- docs/baselines/artifacts/m2_latency.json
- docs/baselines/artifacts/m2_routes_comparison.geojson

Reads committed M2-01/M2-04 baseline GeoJSON fixtures and the consented GPS
evaluation manifest; never fabricates GPS field measurements.
"""

from __future__ import annotations

import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.core.config import settings  # noqa: E402
from app.services.routing_gps_eval import get_gps_dataset_manifest_summary  # noqa: E402
from app.services.routing_registry import capabilities_registry_snapshot, routing_telemetry  # noqa: E402

ARTIFACTS = ROOT / "docs" / "baselines" / "artifacts"


def _load_features(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("type") == "Feature":
        return [doc]
    return doc.get("features", [])


def export_all() -> dict:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now(timezone.utc).isoformat()

    route_rows: list[dict] = []
    comparison_features: list[dict] = []

    sources = [
        ("m2-01-hcmc", ARTIFACTS / "m2-01-hcmc.geojson"),
        ("m2-01-goong-example", ARTIFACTS / "m2-01-goong-example.geojson"),
        ("m2-04-walking", ARTIFACTS / "m2-04-walking.geojson"),
    ]
    for source_label, path in sources:
        for feat in _load_features(path):
            props = feat.get("properties") or {}
            geom = feat.get("geometry") or {}
            if geom.get("type") == "LineString":
                coords_count = len(geom.get("coordinates") or [])
            else:
                coords_count = 0
            dur_s = props.get("duration_sec")
            if dur_s is None:
                dur_s = props.get("provider_duration_s")
            row = {
                "source_artifact": source_label,
                "feature_id": feat.get("id") or props.get("origin") or props.get("name") or "",
                "mode": props.get("mode") or ("walking" if "walking" in source_label else "unknown"),
                "provider": props.get("provider") or props.get("source") or "",
                "network_version": props.get("network_version") or "",
                "status": props.get("status") or ("ok" if coords_count >= 2 else "marker"),
                "distance_m": props.get("distance_m") if props.get("distance_m") is not None else "",
                "duration_sec": dur_s if dur_s is not None else "",
                "vertex_count": coords_count,
            }
            route_rows.append(row)
            comparison_features.append(
                {
                    "type": "Feature",
                    "id": f"{source_label}:{row['feature_id']}",
                    "properties": row,
                    "geometry": geom,
                }
            )

    # 1. m2_routes.csv
    routes_csv = ARTIFACTS / "m2_routes.csv"
    with routes_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "source_artifact",
                "feature_id",
                "mode",
                "provider",
                "network_version",
                "status",
                "distance_m",
                "duration_sec",
                "vertex_count",
            ],
        )
        writer.writeheader()
        writer.writerows(route_rows)

    # 2. m2_eta_metrics.csv (honest pending row when sample_size == 0)
    gps_summary = get_gps_dataset_manifest_summary()
    baseline = gps_summary["baseline_evaluation"]
    eta_csv = ARTIFACTS / "m2_eta_metrics.csv"
    with eta_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "status",
                "mode",
                "time_bucket",
                "sample_size",
                "network_mae_sec",
                "network_median_err_sec",
                "network_p95_err_sec",
                "baseline_mae_sec",
                "baseline_median_err_sec",
                "baseline_p95_err_sec",
            ],
        )
        writer.writeheader()
        if baseline["status"] != "ok":
            writer.writerow(
                {
                    "status": "pending_insufficient_gps",
                    "mode": "all",
                    "time_bucket": "all",
                    "sample_size": 0,
                    "network_mae_sec": "",
                    "network_median_err_sec": "",
                    "network_p95_err_sec": "",
                    "baseline_mae_sec": "",
                    "baseline_median_err_sec": "",
                    "baseline_p95_err_sec": "",
                }
            )
        else:
            for grp in baseline["groups"]:
                net = grp["network_eta"]
                spd = grp["speed_junction_baseline"]
                writer.writerow(
                    {
                        "status": "ok",
                        "mode": grp["mode"],
                        "time_bucket": grp["time_bucket"],
                        "sample_size": grp["sample_size"],
                        "network_mae_sec": net["mae_sec"],
                        "network_median_err_sec": net["median_abs_error_sec"],
                        "network_p95_err_sec": net["p95_abs_error_sec"],
                        "baseline_mae_sec": spd["mae_sec"],
                        "baseline_median_err_sec": spd["median_abs_error_sec"],
                        "baseline_p95_err_sec": spd["p95_abs_error_sec"],
                    }
                )

    # 3. m2_latency.json
    t0 = time.perf_counter()
    # Lightweight deterministic micro-benchmark for route geometry contract serialization
    _ = json.dumps(comparison_features)
    serialize_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    latency_payload = {
        "generated_at": generated_at,
        "config": {
            "routing_provider": settings.routing_provider,
            "departure_bucket_minutes": settings.routing_departure_bucket_minutes,
            "entrance_snap_threshold_m": settings.routing_entrance_snap_threshold_m,
            "max_matrix_size": settings.routing_max_matrix_size,
            "max_candidates": settings.routing_max_candidates,
            "max_concurrency": settings.routing_max_concurrency,
            "circuit_failure_threshold": settings.routing_circuit_failure_threshold,
            "circuit_cooldown_seconds": settings.routing_circuit_cooldown_seconds,
        },
        "gps_field_eval_status": gps_summary["field_collection_status"],
        "gps_sample_size": gps_summary["sample_size"],
        "residual_learning_gate": gps_summary["residual_learning"],
        "route_artifacts_count": len(route_rows),
        "comparison_serialize_ms": serialize_ms,
        "provider_telemetry_snapshot": routing_telemetry.snapshot(),
        "provider_registry": capabilities_registry_snapshot(),
    }
    (ARTIFACTS / "m2_latency.json").write_text(
        json.dumps(latency_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # 4. m2_routes_comparison.geojson
    (ARTIFACTS / "m2_routes_comparison.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": comparison_features}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "routes_exported": len(route_rows),
        "gps_sample_size": gps_summary["sample_size"],
        "gps_status": gps_summary["field_collection_status"],
    }


if __name__ == "__main__":
    print(json.dumps(export_all(), ensure_ascii=False, indent=2))
