"""Hydrate 3D Digital Twin assets, measure GLB inventory, Footprint IoU, Entrance QC & scene performance."""

from __future__ import annotations

import json
import platform
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
API_ROOT = REPO_ROOT / "apps" / "api"
sys.path.insert(0, str(API_ROOT))

from sqlalchemy import select  # noqa: E402

from app.api.routes.admin_digital_twin import api_admin_entrances_qc  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models.entities import LandmarkAsset  # noqa: E402
from app.services.models_3d_registry import (  # noqa: E402
    build_digital_twin_scene,
    ensure_digital_twin_assets_seeded,
    evaluate_all_footprints_qc,
    export_footprint_qc_csv,
    serialize_landmark_asset,
)

ARTIFACTS_DIR = REPO_ROOT / "docs" / "baselines" / "artifacts"


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 3)


def main() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "upgrade", "head"],
        cwd=API_ROOT,
        check=True,
    )

    with SessionLocal() as db:
        seed_info = ensure_digital_twin_assets_seeded(db)
        assets = [
            serialize_landmark_asset(a, zoom=16.0).model_dump(mode="json")
            for a in db.scalars(select(LandmarkAsset).order_by(LandmarkAsset.glb_id.asc())).all()
        ]
        footprint_qc = evaluate_all_footprints_qc(db)
        footprint_csv = export_footprint_qc_csv(db)
        entrance_qc = api_admin_entrances_qc(mode="walking", db=db)

        # Measure viewport scene API latency (p50 / p95) & payload reduction vs eager full-pack download
        pilot_bbox = (10.7680, 106.6880, 10.7860, 106.7100)
        scene_latencies_ms: list[float] = []
        last_scene = None
        for _ in range(25):
            t0 = time.perf_counter()
            last_scene = build_digital_twin_scene(db, bbox=pilot_bbox, zoom=15.6, page=1, page_size=60, include_h3=True)
            scene_latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        low_zoom_scene = build_digital_twin_scene(db, bbox=pilot_bbox, zoom=13.5, page=1, page_size=60, include_h3=False)

    total_all_glb_bytes = sum(a["file_size_bytes"] or 0 for a in assets)
    in_viewport_glb_bytes = sum(
        (a.file_size_bytes or 0) for a in (last_scene.assets if last_scene else []) if a.lod_mode == "glb"
    )
    low_zoom_glb_bytes = sum(
        (a.file_size_bytes or 0) for a in low_zoom_scene.assets if a.lod_mode == "glb"
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    manifest_path = ARTIFACTS_DIR / "digital_twin_asset_manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "generated_at": now_iso,
                "seed_summary": seed_info,
                "total_assets": len(assets),
                "total_glb_size_mb": round(total_all_glb_bytes / (1024 * 1024), 2),
                "assets": assets,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    (ARTIFACTS_DIR / "digital_twin_footprint_iou_qc.csv").write_text(footprint_csv, encoding="utf-8")

    perf_report = {
        "generated_at": now_iso,
        "host_environment": {
            "os": f"{platform.system()} {platform.release()}",
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "loading_optimization": {
            "baseline_eager_all_packs_mb": round(total_all_glb_bytes / (1024 * 1024), 2),
            "viewport_zoom_13_5_extrusion_only_glb_mb": round(low_zoom_glb_bytes / (1024 * 1024), 2),
            "viewport_zoom_15_6_eligible_glb_mb": round(in_viewport_glb_bytes / (1024 * 1024), 2),
            "max_concurrent_glb_streams": 2,
            "out_of_region_packs_excluded_from_saigon_viewport": [
                a["glb_id"]
                for a in assets
                if a["glb_id"] not in {x.glb_id for x in (last_scene.assets if last_scene else [])}
            ],
        },
        "scene_api_benchmark_ms": {
            "iterations": len(scene_latencies_ms),
            "mean_ms": round(statistics.mean(scene_latencies_ms), 3),
            "p50_ms": _pct(scene_latencies_ms, 50),
            "p95_ms": _pct(scene_latencies_ms, 95),
        },
        "footprint_iou_qc_summary": {
            "total_footprints": len(footprint_qc),
            "measured_with_independent_reference": sum(1 for r in footprint_qc if r["iou"] is not None),
            "unknown_without_reference": sum(1 for r in footprint_qc if r["iou"] is None),
            "rows": footprint_qc,
        },
        "entrance_qc_summary": entrance_qc,
    }
    (ARTIFACTS_DIR / "digital_twin_performance_and_qc.json").write_text(
        json.dumps(perf_report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "assets_registered": len(assets),
                "approved_valid_glbs": sum(1 for a in assets if a["glb_valid"] and a["review_status"] == "approved"),
                "baseline_all_packs_mb": perf_report["loading_optimization"]["baseline_eager_all_packs_mb"],
                "low_zoom_glb_mb": perf_report["loading_optimization"]["viewport_zoom_13_5_extrusion_only_glb_mb"],
                "scene_p50_ms": perf_report["scene_api_benchmark_ms"]["p50_ms"],
                "scene_p95_ms": perf_report["scene_api_benchmark_ms"]["p95_ms"],
                "footprints_checked": len(footprint_qc),
                "entrances_checked": entrance_qc["total_entrances"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
