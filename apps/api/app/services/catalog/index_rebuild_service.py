"""Versioned spatial index & POI assignment rebuild and rollback service (M1-40)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.admin_geo_entities import (
    BoundaryManifest,
    IndexRebuildJob,
    M1AdministrativeUnit,
    POIAdminSnapshot,
)
from app.models.entities import AuditLog, POI
from app.services.catalog.h3_lookup_service import build_admin_h3_lookup_for_version
from app.services.catalog.h3_service import PRIMARY_RES, ROLLUP_RES, latlng_to_h3
from app.services.catalog.spatial_join_service import (
    DEFAULT_NEAR_BORDER_METERS,
    LoadedBoundary,
    evaluate_point_assignment,
    load_valid_boundaries,
)
from app.services.catalog.version_sync_service import notify_catalog_version_change


def _format_snapshot_address(poi: POI, unit: M1AdministrativeUnit, parent_name: str | None) -> str:
    base = (poi.address or "").strip()
    suffix = f"{unit.name}, {parent_name}" if parent_name else unit.name
    return f"{base} ({suffix})" if base else suffix


def sync_poi_spatial_fields(
    db: Session,
    poi: POI,
    *,
    boundary_version: str | None = None,
    boundaries: list[LoadedBoundary] | None = None,
    near_border_meters: float = DEFAULT_NEAR_BORDER_METERS,
    activate: bool = True,
    preserve_manual_review: bool = True,
) -> POIAdminSnapshot | None:
    """Recompute `h3_r9` and optional boundary snapshot for a single POI when created or moved."""
    poi.h3_r9 = latlng_to_h3(poi.latitude, poi.longitude, PRIMARY_RES)
    target_version = boundary_version or poi.m1_boundary_version
    if not target_version:
        return None

    loaded = boundaries if boundaries is not None else load_valid_boundaries(db, target_version)
    snap = db.scalar(
        select(POIAdminSnapshot).where(
            POIAdminSnapshot.poi_id == poi.id,
            POIAdminSnapshot.boundary_version == target_version,
        )
    )
    if (
        preserve_manual_review
        and snap is not None
        and snap.assignment_reason in {"admin_approved", "admin_confirmed_outside"}
    ):
        if activate:
            db.execute(
                update(POIAdminSnapshot)
                .where(POIAdminSnapshot.poi_id == poi.id, POIAdminSnapshot.boundary_version != target_version)
                .values(is_current=False)
            )
            snap.is_current = True
            poi.m1_admin_unit_id = snap.admin_unit_id
            poi.m1_boundary_version = target_version
            poi.admin_assignment_status = snap.assignment_status
            if snap.admin_unit_name:
                poi.district = snap.admin_unit_name
        return snap

    outcome = evaluate_point_assignment(
        poi.latitude,
        poi.longitude,
        loaded,
        near_border_meters=near_border_meters,
    )
    if snap is None:
        snap = POIAdminSnapshot(
            id=str(uuid4()),
            poi_id=poi.id,
            boundary_version=target_version,
        )
        db.add(snap)

    snap.assignment_status = outcome.assignment_status
    snap.assignment_reason = outcome.assignment_reason
    snap.candidate_units = outcome.candidate_units
    if outcome.unit is not None:
        snap.admin_unit_id = outcome.unit.id
        snap.admin_unit_code = outcome.unit.code
        snap.admin_unit_name = outcome.unit.name
        snap.parent_unit_name = outcome.parent_name
        snap.address_snapshot = _format_snapshot_address(poi, outcome.unit, outcome.parent_name)
    else:
        snap.admin_unit_id = None
        snap.admin_unit_code = None
        snap.admin_unit_name = None
        snap.parent_unit_name = None
        snap.address_snapshot = poi.address or ""

    if activate:
        db.execute(
            update(POIAdminSnapshot)
            .where(POIAdminSnapshot.poi_id == poi.id, POIAdminSnapshot.boundary_version != target_version)
            .values(is_current=False)
        )
        snap.is_current = True
        poi.m1_admin_unit_id = snap.admin_unit_id
        poi.m1_boundary_version = target_version
        poi.admin_assignment_status = snap.assignment_status
        if snap.admin_unit_name:
            poi.district = snap.admin_unit_name

    return snap


def rebuild_version_index(
    db: Session,
    *,
    boundary_version: str,
    resolutions: Sequence[int] = (ROLLUP_RES, PRIMARY_RES),
    scope: str = "full",
    activate_version: bool = True,
    near_border_meters: float = DEFAULT_NEAR_BORDER_METERS,
    preserve_manual_reviews: bool = True,
    actor_id: str | None = None,
) -> dict[str, object]:
    """Transactionally rebuild `m1_admin_h3_lookup` and/or POI spatial assignments for one version (M1-40)."""
    units_exist = db.scalar(
        select(M1AdministrativeUnit.id).where(M1AdministrativeUnit.version == boundary_version).limit(1)
    )
    if units_exist is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "VERSION_UNITS_NOT_FOUND", "message": f"No administrative units for version {boundary_version!r}."},
        )

    now = datetime.now(timezone.utc)
    lookup_stats: dict[str, object] = {
        "rows_written": 0,
        "core_count": 0,
        "border_count": 0,
        "shared_border_cells": 0,
    }
    pois_processed = 0
    pois_assigned = 0
    pois_ambiguous = 0
    pois_outside = 0

    with db.begin_nested():
        if scope in {"full", "lookup_only"}:
            lookup_stats = build_admin_h3_lookup_for_version(
                db,
                boundary_version,
                resolutions=resolutions,
            )

        if scope in {"full", "poi_only"}:
            boundaries = load_valid_boundaries(db, boundary_version)
            pois = db.scalars(select(POI).order_by(POI.id)).all()
            for poi in pois:
                snap = sync_poi_spatial_fields(
                    db,
                    poi,
                    boundary_version=boundary_version,
                    boundaries=boundaries,
                    near_border_meters=near_border_meters,
                    activate=activate_version,
                    preserve_manual_review=preserve_manual_reviews,
                )
                pois_processed += 1
                if snap is not None:
                    if snap.assignment_status == "assigned":
                        pois_assigned += 1
                    elif snap.assignment_status == "ambiguous":
                        pois_ambiguous += 1
                    else:
                        pois_outside += 1

        job = IndexRebuildJob(
            id=str(uuid4()),
            boundary_version=boundary_version,
            resolutions=sorted({int(r) for r in resolutions}),
            scope=scope,
            status="completed",
            lookup_rows_written=int(lookup_stats.get("rows_written", 0)),
            pois_processed=pois_processed,
            pois_assigned=pois_assigned,
            pois_ambiguous=pois_ambiguous,
            pois_outside=pois_outside,
            triggered_by=actor_id,
            details={
                "activate_version": activate_version,
                "near_border_meters": near_border_meters,
                "lookup": lookup_stats,
            },
            created_at=now,
            completed_at=datetime.now(timezone.utc),
        )
        db.add(job)
        db.add(
            AuditLog(
                id=str(uuid4()),
                actor_id=actor_id,
                action="spatial_index.rebuilt",
                target_type="boundary_version",
                target_id=boundary_version,
                details={
                    "job_id": job.id,
                    "scope": scope,
                    "activate_version": activate_version,
                    "lookup_rows_written": job.lookup_rows_written,
                    "pois_processed": pois_processed,
                    "pois_assigned": pois_assigned,
                    "pois_ambiguous": pois_ambiguous,
                    "pois_outside": pois_outside,
                },
                created_at=now,
            )
        )
        db.flush()

    invalidation = (
        notify_catalog_version_change(
            db,
            reason="boundary_index_activated",
            boundary_version=boundary_version,
            actor_id=actor_id,
        )
        if activate_version
        else None
    )

    return {
        "job_id": job.id,
        "boundary_version": boundary_version,
        "scope": scope,
        "status": job.status,
        "activate_version": activate_version,
        "lookup": lookup_stats,
        "pois": {
            "processed": pois_processed,
            "assigned": pois_assigned,
            "ambiguous": pois_ambiguous,
            "outside": pois_outside,
        },
        **({"invalidation": invalidation} if invalidation is not None else {}),
    }


def rollback_to_boundary_version(
    db: Session,
    *,
    target_version: str,
    actor_id: str | None = None,
) -> dict[str, object]:
    """Atomically roll active POI boundary assignments and manifest status back to `target_version` (M1-40)."""
    target_manifest = db.scalar(select(BoundaryManifest).where(BoundaryManifest.version == target_version))
    if target_manifest is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "BOUNDARY_VERSION_NOT_FOUND", "message": f"Boundary version {target_version!r} not found."},
        )

    now = datetime.now(timezone.utc)
    restored_pois = 0

    with db.begin_nested():
        target_snaps = db.scalars(
            select(POIAdminSnapshot).where(POIAdminSnapshot.boundary_version == target_version)
        ).all()
        if not target_snaps:
            # Build POI snapshots for target_version without losing older snapshots if none existed yet.
            boundaries = load_valid_boundaries(db, target_version)
            for poi in db.scalars(select(POI)).all():
                sync_poi_spatial_fields(
                    db,
                    poi,
                    boundary_version=target_version,
                    boundaries=boundaries,
                    activate=True,
                )
                restored_pois += 1
        else:
            db.execute(
                update(POIAdminSnapshot)
                .where(POIAdminSnapshot.boundary_version != target_version)
                .values(is_current=False)
            )
            poi_map = {
                row.id: row
                for row in db.scalars(select(POI).where(POI.id.in_([s.poi_id for s in target_snaps]))).all()
            }
            for snap in target_snaps:
                snap.is_current = True
                poi = poi_map.get(snap.poi_id)
                if poi is not None:
                    poi.m1_admin_unit_id = snap.admin_unit_id
                    poi.m1_boundary_version = target_version
                    poi.admin_assignment_status = snap.assignment_status
                    if snap.admin_unit_name:
                        poi.district = snap.admin_unit_name
                    restored_pois += 1

        for manifest in db.scalars(select(BoundaryManifest)).all():
            if manifest.version == target_version:
                manifest.status = "published"
            elif manifest.status == "published":
                manifest.status = "rolled_back"

        job = IndexRebuildJob(
            id=str(uuid4()),
            boundary_version=target_version,
            resolutions=[],
            scope="rollback",
            status="completed",
            pois_processed=restored_pois,
            triggered_by=actor_id,
            details={"rolled_back_to": target_version},
            created_at=now,
            completed_at=datetime.now(timezone.utc),
        )
        db.add(job)
        db.add(
            AuditLog(
                id=str(uuid4()),
                actor_id=actor_id,
                action="boundary_version.rolled_back",
                target_type="boundary_version",
                target_id=target_version,
                details={"job_id": job.id, "restored_pois": restored_pois},
                created_at=now,
            )
        )
        db.flush()

    invalidation = notify_catalog_version_change(
        db,
        reason="boundary_version_rollback",
        boundary_version=target_version,
        actor_id=actor_id,
    )

    return {
        "job_id": job.id,
        "active_boundary_version": target_version,
        "restored_pois": restored_pois,
        "status": "rolled_back_active",
        "invalidation": invalidation,
    }
