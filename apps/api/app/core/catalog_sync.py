"""Core read-only catalog & boundary version state shared safely across M1-M5 without boundary violations."""

from __future__ import annotations

import threading
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.admin_geo_entities import BoundaryManifest
from app.models.entities import AuditLog, POI

_LOCK = threading.Lock()
_CATALOG_EPOCH = 1
_ACTIVE_BOUNDARY_CACHE: str | None = None


def bump_catalog_epoch(boundary_version: str | None = None) -> int:
    """Increment the in-process catalog/boundary cache epoch cleanly under a lock."""
    global _CATALOG_EPOCH, _ACTIVE_BOUNDARY_CACHE
    with _LOCK:
        _CATALOG_EPOCH += 1
        if boundary_version:
            _ACTIVE_BOUNDARY_CACHE = boundary_version
        return _CATALOG_EPOCH


def get_catalog_sync_state(db: Session) -> dict[str, Any]:
    """Read current catalog version, active published boundary version, and in-process cache epoch."""
    published_ver = db.scalar(
        select(BoundaryManifest.version)
        .where(BoundaryManifest.status == "published")
        .order_by(BoundaryManifest.published_at.desc(), BoundaryManifest.created_at.desc())
        .limit(1)
    )
    poi_rev_sum = db.scalar(select(func.coalesce(func.sum(POI.data_revision), 0))) or 0
    invalidations = (
        db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "catalog.version_invalidated")) or 0
    )
    with _LOCK:
        epoch = _CATALOG_EPOCH
    ver_tag = f"m1-cat-{published_ver or 'base'}-r{int(poi_rev_sum)}-i{int(invalidations)}"
    return {
        "catalog_version": ver_tag,
        "active_boundary_version": published_ver,
        "cache_epoch": epoch,
        "invalidation_count": int(invalidations),
    }
