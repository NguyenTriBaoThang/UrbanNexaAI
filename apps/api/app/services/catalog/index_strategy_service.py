"""Index strategy inspection, query plan diagnostics, and H3 skew analysis (M1-47)."""

from __future__ import annotations

import time
from collections import Counter
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.models.admin_geo_entities import M1AdminH3Lookup
from app.models.entities import POI
from app.services.catalog.hybrid_query_service import build_postgis_dwithin_filter
from app.services.catalog.spatial_join_service import build_postgis_covers_query


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


def inspect_index_strategy(db: Session, *, boundary_version: str | None = None) -> dict[str, Any]:
    """Compare B-tree H3, composite boundary, and GiST spatial plans + H3 cell skew (M1-47).

    Deliberately avoids claiming O(1) JOIN complexity or uniform load balance across H3 cells.
    Physical partitioning by H3 is deferred unless benchmark skew and row count prove net gain.
    """
    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"

    # 1. Discover active indexes on `pois` and `m1_admin_h3_lookup`
    poi_indexes: list[str] = []
    lookup_indexes: list[str] = []
    if dialect_name == "sqlite":
        poi_indexes = [row[1] for row in db.execute(text("PRAGMA index_list('pois')")).all()]
        lookup_indexes = [row[1] for row in db.execute(text("PRAGMA index_list('m1_admin_h3_lookup')")).all()]
    else:
        poi_indexes = list(
            db.scalars(text("SELECT indexname FROM pg_indexes WHERE tablename = 'pois' ORDER BY indexname")).all()
        )
        lookup_indexes = list(
            db.scalars(
                text("SELECT indexname FROM pg_indexes WHERE tablename = 'm1_admin_h3_lookup' ORDER BY indexname")
            ).all()
        )

    # 2. Sample real cells/units for query plan inspection
    sample_cell = db.scalar(select(POI.h3_r9).where(POI.h3_r9.is_not(None)).limit(1)) or "8965b5662abffff"
    sample_ver = boundary_version or db.scalar(select(M1AdminH3Lookup.boundary_version).limit(1)) or "2025.07"
    sample_unit = (
        db.scalar(select(POI.m1_admin_unit_id).where(POI.m1_admin_unit_id.is_not(None)).limit(1)) or "unit-sample"
    )

    queries = {
        "btree_h3_status": select(POI.id).where(POI.h3_r9 == sample_cell, POI.verification_status == "verified"),
        "composite_boundary_unit_status": select(POI.id).where(
            POI.m1_boundary_version == sample_ver,
            POI.m1_admin_unit_id == sample_unit,
            POI.verification_status == "verified",
        ),
        "lookup_h3_join": (
            select(POI.id, M1AdminH3Lookup.intersection_type)
            .join(M1AdminH3Lookup, M1AdminH3Lookup.cell == POI.h3_r9)
            .where(
                M1AdminH3Lookup.boundary_version == sample_ver,
                M1AdminH3Lookup.res == 9,
                M1AdminH3Lookup.unit_id == sample_unit,
            )
        ),
    }

    plans: dict[str, dict[str, Any]] = {}
    pg_dialect = postgresql.dialect()
    for name, stmt in queries.items():
        t0 = time.perf_counter()
        if dialect_name == "sqlite":
            compiled = stmt.compile(compile_kwargs={"literal_binds": True})
            plan_rows = [dict(row._mapping) for row in db.execute(text(f"EXPLAIN QUERY PLAN {compiled}")).all()]
            db.execute(stmt).all()
        else:
            compiled = stmt.compile(dialect=pg_dialect, compile_kwargs={"literal_binds": True})
            plan_rows = [row[0] for row in db.execute(text(f"EXPLAIN (ANALYZE, FORMAT JSON) {compiled}")).all()]
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)
        plans[name] = {
            "elapsed_ms": elapsed_ms,
            "postgres_sql": str(stmt.compile(dialect=pg_dialect)),
            "plan": plan_rows,
        }

    # Include compiled GiST spatial SQL shapes for PostgreSQL comparison
    gist_plans = {
        "postgis_st_covers": str(build_postgis_covers_query(sample_ver).compile(dialect=pg_dialect)),
        "postgis_st_dwithin_500m": str(
            select(POI.id).where(build_postgis_dwithin_filter(10.7798, 106.6999, 500.0)).compile(dialect=pg_dialect)
        ),
    }

    # 3. Measure H3 R9 cell load skew (non-uniform density across urban cells!)
    r9_cells = list(db.scalars(select(POI.h3_r9).where(POI.h3_r9.is_not(None))).all())
    counts = sorted(Counter(r9_cells).values())
    skew_stats = {
        "total_indexed_pois": len(r9_cells),
        "occupied_r9_cells": len(counts),
        "min_per_cell": counts[0] if counts else 0,
        "p50_per_cell": _percentile([float(c) for c in counts], 50),
        "p95_per_cell": _percentile([float(c) for c in counts], 95),
        "max_per_cell": counts[-1] if counts else 0,
    }

    return {
        "dialect": dialect_name,
        "indexes": {
            "pois": poi_indexes,
            "admin_h3_lookup": lookup_indexes,
        },
        "query_plans": plans,
        "postgis_gist_reference_sql": gist_plans,
        "h3_cell_skew": skew_stats,
        "partitioning_decision": {
            "physical_h3_partitioning_enabled": False,
            "rationale": (
                "Composite B-tree indexes (ix_pois_m1_h3_r9_ver_status, ix_pois_m1_boundary_unit_status) paired with "
                "PostGIS GiST (ix_pois_geom) handle current urban scale without partition overhead. "
                "H3 cell density is skewed toward central business cells, so physical H3 partitioning is not enabled "
                "unless large-scale benchmarks prove measurable gain."
            ),
        },
    }
