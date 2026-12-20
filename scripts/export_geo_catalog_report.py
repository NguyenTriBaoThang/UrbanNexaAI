"""Hydrate pilot boundaries & H3 lookup and export reproducible GeoAI catalog quality & benchmark artifacts."""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
API_ROOT = REPO_ROOT / "apps" / "api"
sys.path.insert(0, str(API_ROOT))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import selectinload  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.models.entities import POI, Experience  # noqa: E402
from app.services.catalog_boundaries import (  # noqa: E402
    DEFAULT_PILOT_BOUNDARY_VERSION,
    ensure_pilot_boundaries_seeded,
    rebuild_admin_h3_lookup,
)
from app.services.catalog_dedup import evaluate_labeled_duplicate_pairs  # noqa: E402
from app.services.catalog_hybrid_query import run_hybrid_spatial_benchmark_and_ablation  # noqa: E402
from app.services.catalog_mapops import build_catalog_dashboard, compute_poi_quality_score  # noqa: E402

ARTIFACTS_DIR = REPO_ROOT / "docs" / "baselines" / "artifacts"

LABELED_DUPLICATE_BENCHMARK_PAIRS: list[dict] = [
    {
        "id": "pair-cross-border-cafe-dup",
        "is_duplicate": True,
        "poi_a": {
            "name": "Cà phê Ven Sông Bạch Đằng",
            "category": "cafe",
            "address": "2 Tôn Đức Thắng",
            "latitude": 10.78449,
            "longitude": 106.70620,
        },
        "poi_b": {
            "name": "Ca phe Ven Song Bach Dang",
            "category": "cafe",
            "address": "02 Ton Duc Thang",
            "latitude": 10.78453,
            "longitude": 106.70622,
        },
    },
    {
        "id": "pair-heritage-alias-dup",
        "is_duplicate": True,
        "poi_a": {
            "name": "Nhà thờ Tân Định",
            "aliases": ["Nhà thờ Màu Hồng", "Tan Dinh Church"],
            "category": "heritage",
            "address": "289 Hai Bà Trưng",
            "latitude": 10.78900,
            "longitude": 106.69080,
        },
        "poi_b": {
            "name": "Tan Dinh Pink Church",
            "aliases": ["Nhà thờ Tân Định"],
            "category": "heritage",
            "address": "289 Hai Ba Trung",
            "latitude": 10.78904,
            "longitude": 106.69083,
        },
    },
    {
        "id": "pair-chain-distinct-branches",
        "is_duplicate": False,
        "poi_a": {
            "name": "Phúc Long Coffee & Tea",
            "category": "cafe",
            "address": "42 Ngô Đức Kế",
            "latitude": 10.77360,
            "longitude": 106.70380,
        },
        "poi_b": {
            "name": "Phúc Long Coffee & Tea",
            "category": "cafe",
            "address": "155 Lê Thánh Tôn",
            "latitude": 10.77290,
            "longitude": 106.69810,
        },
    },
    {
        "id": "pair-same-building-distinct-shops",
        "is_duplicate": False,
        "poi_a": {
            "name": "Takashimaya Saigon Centre",
            "category": "shopping",
            "address": "65 Lê Lợi",
            "latitude": 10.77320,
            "longitude": 106.70050,
        },
        "poi_b": {
            "name": "Pizza 4P's Saigon Centre",
            "category": "food",
            "address": "65 Lê Lợi",
            "latitude": 10.77322,
            "longitude": 106.70052,
        },
    },
    {
        "id": "pair-nearby-distinct-museums",
        "is_duplicate": False,
        "poi_a": {
            "name": "Bưu điện Trung tâm Sài Gòn",
            "category": "heritage",
            "address": "2 Công xã Paris",
            "latitude": 10.77980,
            "longitude": 106.69990,
        },
        "poi_b": {
            "name": "Nhà thờ Đức Bà Sài Gòn",
            "category": "heritage",
            "address": "1 Công xã Paris",
            "latitude": 10.77978,
            "longitude": 106.69905,
        },
    },
]


def upgrade_local_db_to_head() -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "upgrade", "head"],
        cwd=API_ROOT,
        check=True,
    )


def main() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    upgrade_local_db_to_head()

    with SessionLocal() as db:
        ensure_pilot_boundaries_seeded(db, boundary_version=DEFAULT_PILOT_BOUNDARY_VERSION, rebuild_lookup=False)
        lookup_info = rebuild_admin_h3_lookup(db, boundary_version=DEFAULT_PILOT_BOUNDARY_VERSION)

        pois = db.scalars(
            select(POI).options(selectinload(POI.entrances), selectinload(POI.experiences).selectinload(Experience.slots))
        ).all()
        for poi in pois:
            q_res = compute_poi_quality_score(db, poi)
            poi.quality_score = q_res["score"]
            poi.quality_version = q_res["formula_version"]
            poi.quality_breakdown = q_res["components"]
        db.commit()

        dashboard = build_catalog_dashboard(db, boundary_version=DEFAULT_PILOT_BOUNDARY_VERSION)
        benchmark = run_hybrid_spatial_benchmark_and_ablation(db, iterations=20)
        dedup_eval = evaluate_labeled_duplicate_pairs(LABELED_DUPLICATE_BENCHMARK_PAIRS)

        # Build field audit sample manifest (up to 15 representative published POIs in pilot wards)
        pilot_pois = [p for p in pois if p.catalog_status == "published" and p.ward_code][:15]
        audit_sample = [
            {
                "poi_id": p.id,
                "name": p.name,
                "ward_code": p.ward_code,
                "h3_r9": p.h3_r9,
                "coordinates": [p.latitude, p.longitude],
                "active_entrances": len([e for e in p.entrances if e.active and e.deleted_at is None]),
                "has_opening_hours": bool(p.opening_hours or p.structured_hours),
                "source_url": p.source_url,
                "verification_status": p.verification_status,
                "quality_score": p.quality_score,
            }
            for p in pilot_pois
        ]

    generated_at = datetime.now(timezone.utc).isoformat()
    quality_path = ARTIFACTS_DIR / "geo_catalog_quality_report.json"
    quality_path.write_text(
        json.dumps(
            {
                "generated_at": generated_at,
                "lookup_build": lookup_info,
                "dashboard": dashboard,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    ablation_path = ARTIFACTS_DIR / "geo_catalog_ablation_and_dedup.json"
    ablation_path.write_text(
        json.dumps(
            {
                "generated_at": generated_at,
                "spatial_benchmark_and_ablation": benchmark,
                "cross_border_duplicate_evaluation": dedup_eval,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    sample_path = ARTIFACTS_DIR / "geo_catalog_field_audit_sample.json"
    sample_path.write_text(
        json.dumps(
            {
                "generated_at": generated_at,
                "sample_size": len(audit_sample),
                "items": audit_sample,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    csv_path = ARTIFACTS_DIR / "geo_catalog_hybrid_benchmark.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["mode", "mean_ms", "p50_ms", "p95_ms", "exact_recall_parity"])
        all_parity = all(w["exact_id_parity"] for w in benchmark["ward_parity"])
        for mode_name, stats in benchmark["ablation"].items():
            writer.writerow([mode_name, stats["mean_ms"], stats["p50_ms"], stats["p95_ms"], all_parity])

    print(
        json.dumps(
            {
                "published_pois": dashboard["poi_counts"]["total_published"],
                "real_verified": dashboard["poi_counts"]["real_verified"],
                "simulated_or_demo": dashboard["poi_counts"]["simulated_or_demo"],
                "active_wards": len(dashboard["spatial_coverage"]["units"]),
                "eligible_r9_cells": dashboard["spatial_coverage"]["overall_deduplicated"]["eligible_r9_cells"],
                "valid_r9_cells": dashboard["spatial_coverage"]["overall_deduplicated"]["valid_r9_cells"],
                "dedup_f1": dedup_eval["f1"],
                "exact_hybrid_parity": all_parity,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
