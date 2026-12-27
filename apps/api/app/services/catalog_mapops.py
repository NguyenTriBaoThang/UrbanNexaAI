"""MapOps, Quality, Atomic Publish & KPI."""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timezone
from uuid import uuid4

from geoalchemy2.elements import WKTElement
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.spatial import geodesic_distance_meters, make_point_wkt
from app.models.entities import (
    POI,
    AdminH3Lookup,
    AdministrativeUnit,
    AuditLog,
    Booking,
    CatalogOutboxEvent,
    DuplicateCandidate,
    Evidence,
    Experience,
    ExperienceSlot,
    Itinerary,
    ItineraryStop,
    MapOpsKpiSnapshot,
    MapOpsTask,
    PageView,
    POIEntrance,
    POIFootprint,
    POIFootprintLink,
    POIVersion,
    User,
)
from app.schemas.geo_catalog import (
    EntranceInput,
    EntranceUpdateInput,
    FootprintInput,
    FootprintLinkInput,
    MapOpsTaskCreateRequest,
    MapOpsTaskUpdateRequest,
    POIDraftCreateOrEditRequest,
    POIPublishRequest,
    POIRollbackRequest,
    ProviderProposalRequest,
)
from app.services.catalog_boundaries import active_boundary_version, assign_point_to_admin_unit
from app.services.catalog_h3_geometry import (
    cell_to_parent,
    lat_lon_to_cell,
    validate_lat_lon,
    validate_polygon_geojson,
)
from app.services.catalog_hours import has_known_hours
from app.services.evidence_service import REQUIRED_FIELDS, is_current_and_unexpired, proven_fields

QUALITY_FORMULA_VERSION = "qscore-v1.0"

DEFAULT_PRIORITY_WEIGHTS: dict[str, float] = {
    "anonymous_views": 0.25,
    "dependent_itineraries": 0.30,
    "staleness_days": 0.20,
    "missing_fields": 0.25,
}

DEFAULT_KPI_WEIGHTS: dict[str, float] = {
    "quality_weight": 10.0,
    "coverage_weight": 15.0,
}


class OptimisticLockConflictError(Exception):
    """Raised when `expected_revision` does not match `POI.data_revision` (HTTP 409)."""


class TaskScopeConflictError(Exception):
    """Raised when an open MapOps task already claims overlapping H3 cells / scope (HTTP 409)."""


class OwnershipPermissionError(Exception):
    """Raised when a provider attempts to modify a POI they do not own (HTTP 403)."""


def _point_geom_value(db: Session, longitude: float, latitude: float):
    wkt = make_point_wkt(longitude, latitude)
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        return WKTElement(wkt, srid=4326)
    return wkt


def _multipoly_geom_value(db: Session, wkt: str):
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        return WKTElement(wkt, srid=4326)
    return wkt


# ---------------------------------------------------------------------------
# Versioned POI Quality Score
# ---------------------------------------------------------------------------


def compute_poi_quality_score(
    db: Session,
    poi: POI,
    *,
    now: datetime | None = None,
) -> dict:
    """Compute 0..100 versioned quality score with transparent component breakdown.

    Missing required fields or missing/expired evidence strictly prevents operational 'verified' state.
    """
    eval_now = now or datetime.now(timezone.utc)
    active_ents = [e for e in (poi.entrances or []) if e.active and e.deleted_at is None]

    # 1. Completeness (max 25)
    comp_pts = 0.0
    missing_fields: list[str] = []
    if (poi.name or "").strip():
        comp_pts += 5.0
    else:
        missing_fields.append("name")
    if (poi.address or "").strip():
        comp_pts += 5.0
    else:
        missing_fields.append("address")
    if (poi.category or "").strip():
        comp_pts += 4.0
    else:
        missing_fields.append("category")
    if has_known_hours(poi.structured_hours, poi.opening_hours):
        comp_pts += 5.0
    else:
        missing_fields.append("opening_hours")
    if active_ents:
        comp_pts += 4.0
    else:
        missing_fields.append("entrances")
    if poi.tags or (poi.description or "").strip():
        comp_pts += 2.0

    # 2. Source trust & attribution (max 20)
    src_pts = 0.0
    if (poi.source_url or "").strip():
        src_pts += 12.0
    if (poi.source_attribution or "").strip():
        src_pts += 8.0
    if src_pts == 0.0:
        missing_fields.append("source")

    # 3. Freshness (max 15)
    upd = poi.updated_at
    if upd is not None:
        upd_utc = upd.replace(tzinfo=timezone.utc) if upd.tzinfo is None else upd
        age_days = max(0.0, (eval_now - upd_utc).total_seconds() / 86400.0)
        fresh_pts = round(max(0.0, 15.0 * (1.0 - min(age_days, 365.0) / 365.0)), 2)
    else:
        fresh_pts = 5.0

    # 4. Coordinate precision & entrance coherence (max 15)
    coord_pts = 0.0
    try:
        validate_lat_lon(poi.latitude, poi.longitude, require_vn_bounds=True)
        coord_pts += 10.0
        if active_ents:
            min_ent_dist = min(
                geodesic_distance_meters(poi.latitude, poi.longitude, e.latitude, e.longitude) for e in active_ents
            )
            if min_ent_dist <= 250.0:
                coord_pts += 5.0
    except ValueError:
        missing_fields.append("valid_coordinates")

    # 5. Evidence validity (max 25)
    ev_rows = db.scalars(
        select(Evidence).where(Evidence.target_type == "poi", Evidence.target_id == poi.id)
    ).all()
    valid_evs = [e for e in ev_rows if e.verification_status == "verified" and is_current_and_unexpired(e, eval_now)]
    cov = proven_fields(poi, valid_evs)
    req_poi_fields = REQUIRED_FIELDS["poi"]
    cov_ratio = len(cov & req_poi_fields) / max(1, len(req_poi_fields))
    ev_pts = round(25.0 * cov_ratio, 2)

    operationally_verified = (
        poi.verification_status == "verified"
        and req_poi_fields.issubset(cov)
        and "name" not in missing_fields
        and "address" not in missing_fields
        and "valid_coordinates" not in missing_fields
    )
    if not valid_evs:
        missing_fields.append("valid_evidence")

    total_score = round(min(100.0, comp_pts + src_pts + fresh_pts + coord_pts + ev_pts), 2)
    if not operationally_verified:
        # Cap unverified / missing-evidence records below verified tier
        total_score = min(total_score, 84.0)

    return {
        "score": total_score,
        "formula_version": QUALITY_FORMULA_VERSION,
        "operationally_verified": operationally_verified,
        "missing_fields": missing_fields,
        "components": {
            "completeness": comp_pts,
            "source_trust": src_pts,
            "freshness": fresh_pts,
            "coordinate_precision": coord_pts,
            "evidence_validity": ev_pts,
        },
    }


# ---------------------------------------------------------------------------
# Entrances & Shared Building Footprints (M:N)
# ---------------------------------------------------------------------------


def create_poi_entrance(
    db: Session,
    poi_id: str,
    req: EntranceInput,
    *,
    actor_id: str | None = None,
) -> POIEntrance:
    poi = db.get(POI, poi_id)
    if poi is None:
        raise LookupError(f"POI not found: {poi_id}")
    lat, lon = validate_lat_lon(req.latitude, req.longitude)

    if req.is_primary:
        for existing in db.scalars(select(POIEntrance).where(POIEntrance.poi_id == poi_id)).all():
            existing.is_primary = False

    ent = POIEntrance(
        id=str(uuid4()),
        poi_id=poi_id,
        label=req.label.strip(),
        access_type=req.access_type,
        latitude=lat,
        longitude=lon,
        geom=_point_geom_value(db, lon, lat),
        allowed_modes=list(req.allowed_modes),
        opening_hours=dict(req.opening_hours),
        priority=req.priority,
        wheelchair_accessible=req.wheelchair_accessible,
        is_primary=req.is_primary,
        active=req.active,
    )
    db.add(ent)
    poi.data_revision = (poi.data_revision or 1) + 1
    poi.data_version = f"catalog-v{poi.data_revision}"
    db.add(
        CatalogOutboxEvent(
            id=str(uuid4()),
            event_type="EntranceChanged",
            aggregate_type="poi_entrance",
            aggregate_id=ent.id,
            catalog_version=poi.data_version,
            boundary_version=poi.boundary_version,
            old_h3_r9=poi.h3_r9,
            new_h3_r9=lat_lon_to_cell(lat, lon, 9),
            payload={"poi_id": poi_id, "entrance_id": ent.id, "action": "created"},
            idempotency_key=f"ent-create:{ent.id}:{poi.data_revision}",
            status="pending",
        )
    )
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="catalog.entrance.created",
            target_type="poi_entrance",
            target_id=ent.id,
            details={"poi_id": poi_id, "label": ent.label, "access_type": ent.access_type},
        )
    )
    db.commit()
    db.refresh(ent)
    return ent


def update_poi_entrance(
    db: Session,
    entrance_id: str,
    req: EntranceUpdateInput,
    *,
    actor_id: str | None = None,
) -> POIEntrance:
    ent = db.get(POIEntrance, entrance_id)
    if ent is None or ent.deleted_at is not None:
        raise LookupError(f"Active entrance not found: {entrance_id}")
    poi = db.get(POI, ent.poi_id)

    new_lat = req.latitude if req.latitude is not None else ent.latitude
    new_lon = req.longitude if req.longitude is not None else ent.longitude
    validate_lat_lon(new_lat, new_lon)
    old_cell = lat_lon_to_cell(ent.latitude, ent.longitude, 9)
    new_cell = lat_lon_to_cell(new_lat, new_lon, 9)

    if req.label is not None:
        ent.label = req.label.strip()
    if req.access_type is not None:
        ent.access_type = req.access_type
    if req.latitude is not None or req.longitude is not None:
        ent.latitude = new_lat
        ent.longitude = new_lon
        ent.geom = _point_geom_value(db, new_lon, new_lat)
    if req.allowed_modes is not None:
        ent.allowed_modes = list(req.allowed_modes)
    if req.opening_hours is not None:
        ent.opening_hours = dict(req.opening_hours)
    if req.priority is not None:
        ent.priority = req.priority
    if req.wheelchair_accessible is not None:
        ent.wheelchair_accessible = req.wheelchair_accessible
    if req.is_primary is not None:
        if req.is_primary:
            for sib in db.scalars(select(POIEntrance).where(POIEntrance.poi_id == ent.poi_id)).all():
                sib.is_primary = sib.id == ent.id
        else:
            ent.is_primary = False
    if req.active is not None:
        ent.active = req.active

    cat_ver = "v1"
    if poi is not None:
        poi.data_revision = (poi.data_revision or 1) + 1
        poi.data_version = f"catalog-v{poi.data_revision}"
        cat_ver = poi.data_version

    db.add(
        CatalogOutboxEvent(
            id=str(uuid4()),
            event_type="EntranceChanged",
            aggregate_type="poi_entrance",
            aggregate_id=ent.id,
            catalog_version=cat_ver,
            boundary_version=poi.boundary_version if poi else None,
            old_h3_r9=old_cell,
            new_h3_r9=new_cell,
            payload={"poi_id": ent.poi_id, "entrance_id": ent.id, "action": "updated"},
            idempotency_key=f"ent-update:{ent.id}:{uuid4().hex[:8]}",
            status="pending",
        )
    )
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="catalog.entrance.updated",
            target_type="poi_entrance",
            target_id=ent.id,
            details={"poi_id": ent.poi_id, "old_cell": old_cell, "new_cell": new_cell},
        )
    )
    db.commit()
    db.refresh(ent)
    return ent


def soft_delete_poi_entrance(db: Session, entrance_id: str, *, actor_id: str | None = None) -> dict:
    ent = db.get(POIEntrance, entrance_id)
    if ent is None:
        raise LookupError(f"Entrance not found: {entrance_id}")
    ent.active = False
    ent.deleted_at = datetime.now(timezone.utc)
    poi = db.get(POI, ent.poi_id)
    cat_ver = "v1"
    if poi is not None:
        poi.data_revision = (poi.data_revision or 1) + 1
        poi.data_version = f"catalog-v{poi.data_revision}"
        cat_ver = poi.data_version

    db.add(
        CatalogOutboxEvent(
            id=str(uuid4()),
            event_type="EntranceChanged",
            aggregate_type="poi_entrance",
            aggregate_id=ent.id,
            catalog_version=cat_ver,
            boundary_version=poi.boundary_version if poi else None,
            old_h3_r9=lat_lon_to_cell(ent.latitude, ent.longitude, 9),
            new_h3_r9=None,
            payload={"poi_id": ent.poi_id, "entrance_id": ent.id, "action": "soft_deleted"},
            idempotency_key=f"ent-del:{ent.id}:{cat_ver}",
            status="pending",
        )
    )
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="catalog.entrance.soft_deleted",
            target_type="poi_entrance",
            target_id=ent.id,
            details={"poi_id": ent.poi_id},
        )
    )
    db.commit()
    return {"entrance_id": ent.id, "poi_id": ent.poi_id, "active": False, "soft_deleted": True}


def create_footprint_and_link(
    db: Session,
    req: FootprintInput,
    *,
    actor_id: str | None = None,
) -> dict:
    """Create building footprint polygon by explicit POI ID (never by fuzzy name matching)."""
    poi = db.get(POI, req.poi_id)
    if poi is None:
        raise LookupError(f"POI not found: {req.poi_id}")
    val = validate_polygon_geojson(req.geojson)
    if not val.is_valid:
        raise ValueError(f"Invalid footprint polygon geometry: {val.errors}")

    fp = POIFootprint(
        id=str(uuid4()),
        poi_id=poi.id,
        geom=_multipoly_geom_value(db, val.wkt),
        height_m=req.height_m,
        levels=req.levels,
        glb_model_id=req.glb_model_id,
        source_ref=req.source_ref,
    )
    db.add(fp)
    db.flush()
    link = POIFootprintLink(
        id=str(uuid4()),
        poi_id=poi.id,
        footprint_id=fp.id,
        relation_role="primary_building",
    )
    db.add(link)
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="catalog.footprint.created",
            target_type="poi_footprint",
            target_id=fp.id,
            details={"poi_id": poi.id, "height_m": req.height_m},
        )
    )
    db.commit()
    return {"footprint_id": fp.id, "linked_poi_ids": [poi.id]}


def link_shared_footprint_to_poi(
    db: Session,
    footprint_id: str,
    req: FootprintLinkInput,
    *,
    actor_id: str | None = None,
) -> dict:
    """Share an existing building footprint across multiple co-located POIs via explicit ID link."""
    fp = db.get(POIFootprint, footprint_id)
    poi = db.get(POI, req.poi_id)
    if fp is None or poi is None:
        raise LookupError("Both footprint_id and poi_id must exist")

    existing = db.scalars(
        select(POIFootprintLink).where(
            POIFootprintLink.poi_id == poi.id,
            POIFootprintLink.footprint_id == fp.id,
        )
    ).first()
    if existing is None:
        existing = POIFootprintLink(
            id=str(uuid4()),
            poi_id=poi.id,
            footprint_id=fp.id,
            relation_role=req.relation_role,
            floor_label=req.floor_label,
        )
        db.add(existing)
    else:
        existing.relation_role = req.relation_role
        existing.floor_label = req.floor_label

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="catalog.footprint.linked",
            target_type="poi_footprint",
            target_id=fp.id,
            details={"poi_id": poi.id, "relation_role": req.relation_role, "floor_label": req.floor_label},
        )
    )
    db.commit()
    all_links = db.scalars(select(POIFootprintLink).where(POIFootprintLink.footprint_id == fp.id)).all()
    return {"footprint_id": fp.id, "linked_poi_ids": [lnk.poi_id for lnk in all_links]}


# ---------------------------------------------------------------------------
# Drafts, Proposals & Atomic Publish
# ---------------------------------------------------------------------------


def _poi_snapshot_dict(poi: POI) -> dict:
    return {
        "name": poi.name,
        "aliases": list(poi.aliases or []),
        "category": poi.category,
        "latitude": poi.latitude,
        "longitude": poi.longitude,
        "address": poi.address or "",
        "description": poi.description or "",
        "opening_hours": poi.opening_hours,
        "structured_hours": dict(poi.structured_hours or {}),
        "ticket_info": poi.ticket_info,
        "tags": list(poi.tags or []),
        "source_url": poi.source_url,
        "source_attribution": poi.source_attribution,
        "h3_r9": poi.h3_r9,
        "h3_r8": poi.h3_r8,
        "admin_unit_id": poi.admin_unit_id,
        "ward_code": poi.ward_code,
        "boundary_version": poi.boundary_version,
        "verification_status": poi.verification_status,
        "entrances": [
            {
                "id": e.id,
                "label": e.label,
                "access_type": e.access_type,
                "latitude": e.latitude,
                "longitude": e.longitude,
                "allowed_modes": list(e.allowed_modes or []),
                "opening_hours": dict(e.opening_hours or {}),
                "priority": e.priority,
                "wheelchair_accessible": bool(e.wheelchair_accessible),
                "is_primary": bool(e.is_primary),
                "active": bool(e.active),
            }
            for e in (poi.entrances or [])
            if e.deleted_at is None
        ],
    }


def _compute_snapshot_diff(before: dict, after: dict) -> dict:
    diff: dict[str, dict] = {}
    for key in (
        "name",
        "aliases",
        "category",
        "latitude",
        "longitude",
        "address",
        "opening_hours",
        "structured_hours",
        "ticket_info",
        "tags",
        "h3_r9",
        "ward_code",
    ):
        if before.get(key) != after.get(key):
            diff[key] = {"before": before.get(key), "after": after.get(key)}
    return diff


def save_poi_draft(
    db: Session,
    req: POIDraftCreateOrEditRequest,
    *,
    actor_id: str | None = None,
) -> dict:
    """Save draft POI or draft version on an existing POI without leaking to public catalog."""
    lat, lon = validate_lat_lon(req.latitude, req.longitude)
    new_r9 = lat_lon_to_cell(lat, lon, 9)
    new_r8 = cell_to_parent(new_r9, 8)
    assign = assign_point_to_admin_unit(db, lat, lon)

    if req.poi_id is None:
        # One draft per OSM object. A unique stable key also protects simultaneous imports.
        osm = re.fullmatch(r"https://www\.openstreetmap\.org/((?:node|way|relation)/[0-9]+)", req.source_url or "")
        stable_key = f"poi-draft-{uuid4().hex[:10]}"
        if osm:
            stable_key = "osm:" + osm[1]
            if db.scalar(select(POI.id).where((POI.source_url == req.source_url) | (POI.stable_key == stable_key))):
                raise OptimisticLockConflictError("This OpenStreetMap object is already in the catalog.")
        poi = POI(
            id=str(uuid4()),
            stable_key=stable_key,
            name=req.name.strip(),
            aliases=list(req.aliases),
            category=req.category.strip().lower(),
            latitude=lat,
            longitude=lon,
            geom=_point_geom_value(db, lon, lat),
            h3_r9=new_r9,
            h3_r8=new_r8,
            admin_unit_id=assign.admin_unit_id,
            ward_code=assign.ward_code,
            boundary_version=assign.boundary_version,
            boundary_ambiguous=assign.boundary_ambiguous,
            address=req.address.strip(),
            description=req.description,
            opening_hours=req.opening_hours,
            structured_hours=dict(req.structured_hours or {}),
            ticket_info=req.ticket_info,
            tags=list(req.tags),
            source_url=req.source_url,
            source_attribution=req.source_attribution,
            catalog_status="draft",  # Invisible to public catalog APIs!
            published_version=1,
            verification_status="unverified",
            data_revision=1,
            data_version="catalog-draft-v1",
        )
        db.add(poi)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            if osm and db.scalar(select(POI.id).where(POI.stable_key == stable_key)):
                raise OptimisticLockConflictError("This OpenStreetMap object is already in the catalog.") from exc
            raise
        before_snap: dict = {}
        next_ver_num = 1
    else:
        poi = db.scalars(
            select(POI).options(selectinload(POI.entrances)).where(POI.id == req.poi_id)
        ).first()
        if poi is None:
            raise LookupError(f"POI not found: {req.poi_id}")
        if req.expected_revision is not None and req.expected_revision != poi.data_revision:
            raise OptimisticLockConflictError(
                f"Revision conflict: expected {req.expected_revision}, actual {poi.data_revision}"
            )
        before_snap = _poi_snapshot_dict(poi)
        max_ver = db.scalar(select(func.max(POIVersion.version_number)).where(POIVersion.poi_id == poi.id)) or 0
        next_ver_num = max(max_ver, poi.published_version) + 1

    optional = {
        "aliases": list(req.aliases),
        "address": req.address.strip(),
        "description": req.description,
        "opening_hours": req.opening_hours,
        "structured_hours": dict(req.structured_hours or {}),
        "ticket_info": req.ticket_info,
        "tags": list(req.tags),
        "source_url": req.source_url,
        "source_attribution": req.source_attribution,
    }
    draft_snapshot = {
        "name": req.name.strip(),
        "category": req.category.strip().lower(),
        "latitude": lat,
        "longitude": lon,
        # Only what the editor sent: publishing leaves the other fields alone, and an empty value sent on purpose clears.
        **{name: value for name, value in optional.items() if name in req.model_fields_set},
        "h3_r9": new_r9,
        "h3_r8": new_r8,
        "admin_unit_id": assign.admin_unit_id,
        "ward_code": assign.ward_code,
        "boundary_version": assign.boundary_version,
        "entrances": (
            [e.model_dump() for e in req.entrances]
            if req.entrances is not None
            else before_snap.get("entrances", [])
        ),
    }
    diff = _compute_snapshot_diff(before_snap, before_snap | draft_snapshot) if before_snap else {"created": draft_snapshot}
    coord_shift_m = (
        round(geodesic_distance_meters(poi.latitude, poi.longitude, lat, lon), 2) if before_snap else 0.0
    )

    ver_row = POIVersion(
        id=str(uuid4()),
        poi_id=poi.id,
        version_number=next_ver_num,
        status="draft",
        snapshot=draft_snapshot,
        diff_from_prev=diff,
        reason=req.reason,
        catalog_version=poi.data_version,
        created_by=actor_id,
    )
    db.add(ver_row)
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="catalog.poi.draft_saved",
            target_type="poi",
            target_id=poi.id,
            details={"version_number": next_ver_num, "coord_shift_m": coord_shift_m, "new_h3_r9": new_r9},
        )
    )
    db.commit()
    return {
        "poi_id": poi.id,
        "catalog_status": poi.catalog_status,
        "draft_version_number": next_ver_num,
        "current_data_revision": poi.data_revision,
        "preview": {
            "old_coordinates": [poi.latitude, poi.longitude] if before_snap else None,
            "new_coordinates": [lat, lon],
            "coordinate_shift_m": coord_shift_m,
            "old_h3_r9": poi.h3_r9 if before_snap else None,
            "new_h3_r9": new_r9,
            "new_ward_code": assign.ward_code,
            "boundary_ambiguous": assign.boundary_ambiguous,
            "diff": diff,
        },
    }


def submit_provider_proposal(
    db: Session,
    user: User,
    req: ProviderProposalRequest,
) -> dict:
    """Partner submits evidence-backed POI proposal into `pending_review` (ownership enforced)."""
    poi = db.scalars(select(POI).options(selectinload(POI.experiences)).where(POI.id == req.poi_id)).first()
    if poi is None:
        raise LookupError(f"POI not found: {req.poi_id}")

    owns_poi = bool(user.provider_id and poi.submitted_by_provider_id == user.provider_id)
    owns_exp = bool(user.provider_id and any(exp.provider_id == user.provider_id for exp in (poi.experiences or [])))
    if user.role != "admin" and not (owns_poi or owns_exp):
        raise OwnershipPermissionError("Provider may only propose updates for own POIs or experiences")

    allowed_fields = {
        "name",
        "aliases",
        "address",
        "description",
        "opening_hours",
        "structured_hours",
        "ticket_info",
        "tags",
        "latitude",
        "longitude",
        "entrances",
    }
    disallowed = set(req.proposed_changes.keys()) - allowed_fields
    if disallowed:
        raise ValueError(f"Disallowed fields in provider proposal: {sorted(disallowed)}")

    base_snap = _poi_snapshot_dict(poi)
    merged_snap = dict(base_snap)
    merged_snap.update({k: v for k, v in req.proposed_changes.items() if k in allowed_fields})
    validate_lat_lon(float(merged_snap["latitude"]), float(merged_snap["longitude"]))

    max_ver = db.scalar(select(func.max(POIVersion.version_number)).where(POIVersion.poi_id == poi.id)) or 0
    ver_num = max(max_ver, poi.published_version) + 1

    ev = Evidence(
        id=str(uuid4()),
        source_uri=req.source_uri,
        source_type="provider_proposal",
        source_label=req.source_label,
        license=req.license,
        notes=req.reason,
        submitted_by=user.id,
        target_type="poi",
        target_id=poi.id,
        target_revision=poi.data_revision + 1,
        fields_covered=list(req.fields_covered or list(req.proposed_changes.keys())),
        observed_at=datetime.now(timezone.utc),
        verification_status="pending",  # Requires reviewer/admin approval before becoming verified!
    )
    db.add(ev)
    ver_row = POIVersion(
        id=str(uuid4()),
        poi_id=poi.id,
        version_number=ver_num,
        status="pending_review",
        snapshot=merged_snap,
        diff_from_prev=_compute_snapshot_diff(base_snap, merged_snap),
        reason=req.reason,
        catalog_version=poi.data_version,
        created_by=user.id,
    )
    db.add(ver_row)
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=user.id,
            action="catalog.provider.proposal_submitted",
            target_type="poi",
            target_id=poi.id,
            details={"version_number": ver_num, "evidence_id": ev.id, "fields": list(req.proposed_changes.keys())},
        )
    )
    db.commit()
    return {
        "poi_id": poi.id,
        "proposal_version_number": ver_num,
        "status": "pending_review",
        "evidence_id": ev.id,
    }


def publish_poi_atomic(
    db: Session,
    poi_id: str,
    req: POIPublishRequest,
    *,
    actor_id: str | None = None,
) -> dict:
    """Atomic DB transaction committing POI, entrances, H3, version snapshot, audit & outbox."""
    poi = db.scalars(select(POI).options(selectinload(POI.entrances)).where(POI.id == poi_id)).first()
    if poi is None:
        raise LookupError(f"POI not found: {poi_id}")

    if req.expected_revision != poi.data_revision:
        raise OptimisticLockConflictError(
            f"Optimistic lock conflict on POI {poi.id}: expected_revision={req.expected_revision}, "
            f"current_revision={poi.data_revision}"
        )

    target_ver: POIVersion | None = None
    if req.version_number is not None:
        target_ver = db.scalars(
            select(POIVersion).where(
                POIVersion.poi_id == poi.id,
                POIVersion.version_number == req.version_number,
            )
        ).first()
        if target_ver is None:
            raise LookupError(f"POI version {req.version_number} not found for POI {poi.id}")
    else:
        target_ver = db.scalars(
            select(POIVersion)
            .where(POIVersion.poi_id == poi.id, POIVersion.status.in_(["draft", "pending_review"]))
            .order_by(POIVersion.version_number.desc())
            .limit(1)
        ).first()

    old_r9 = poi.h3_r9
    old_lat, old_lon = poi.latitude, poi.longitude
    before_snap = _poi_snapshot_dict(poi)

    if target_ver is not None:
        snap = target_ver.snapshot or {}
        lat, lon = validate_lat_lon(float(snap.get("latitude", poi.latitude)), float(snap.get("longitude", poi.longitude)))
        poi.name = str(snap.get("name", poi.name)).strip()
        poi.aliases = list(snap.get("aliases", poi.aliases or []))
        poi.category = str(snap.get("category", poi.category)).strip().lower()
        poi.latitude = lat
        poi.longitude = lon
        poi.geom = _point_geom_value(db, lon, lat)
        poi.address = str(snap.get("address", poi.address or ""))
        poi.description = str(snap.get("description", poi.description or ""))
        poi.opening_hours = snap.get("opening_hours", poi.opening_hours)
        poi.structured_hours = dict(snap.get("structured_hours", poi.structured_hours) or {})
        poi.ticket_info = snap.get("ticket_info", poi.ticket_info)
        poi.tags = list(snap.get("tags", poi.tags or []))
        poi.source_url = snap.get("source_url", poi.source_url)
        poi.source_attribution = snap.get("source_attribution", poi.source_attribution)

        if "entrances" in snap and isinstance(snap["entrances"], list) and snap["entrances"]:
            # Sync entrances from draft snapshot if newly specified without IDs
            new_ent_specs = [e for e in snap["entrances"] if isinstance(e, dict) and not e.get("id")]
            for espec in new_ent_specs:
                elat, elon = validate_lat_lon(float(espec["latitude"]), float(espec["longitude"]))
                db.add(
                    POIEntrance(
                        id=str(uuid4()),
                        poi_id=poi.id,
                        label=str(espec.get("label") or "Main Gate"),
                        access_type=str(espec.get("access_type") or "main"),
                        latitude=elat,
                        longitude=elon,
                        geom=_point_geom_value(db, elon, elat),
                        allowed_modes=list(espec.get("allowed_modes") or ["walk", "motorbike", "car"]),
                        opening_hours=dict(espec.get("opening_hours") or {}),
                        priority=int(espec.get("priority") or 1),
                        wheelchair_accessible=bool(espec.get("wheelchair_accessible", False)),
                        is_primary=bool(espec.get("is_primary", False)),
                        active=bool(espec.get("active", True)),
                    )
                )
    else:
        lat, lon = validate_lat_lon(poi.latitude, poi.longitude)

    # Recompute spatial H3 & administrative boundary tags atomically
    new_r9 = lat_lon_to_cell(lat, lon, 9)
    new_r8 = cell_to_parent(new_r9, 8)
    assign = assign_point_to_admin_unit(db, lat, lon)
    poi.h3_r9 = new_r9
    poi.h3_r8 = new_r8
    poi.admin_unit_id = assign.admin_unit_id
    poi.ward_code = assign.ward_code
    poi.boundary_version = assign.boundary_version
    poi.boundary_ambiguous = assign.boundary_ambiguous

    # Bump revision & catalog_version
    old_revision, old_status = poi.data_revision, poi.verification_status
    poi.data_revision = (poi.data_revision or 1) + 1
    new_cat_ver = f"catalog-v{poi.data_revision}"
    poi.data_version = new_cat_ver
    poi.catalog_status = "published"

    if req.verification_status is not None:
        poi.verification_status = req.verification_status

    db.flush()
    evidence = db.scalars(select(Evidence).where(Evidence.target_type == "poi", Evidence.target_id == poi.id)).all()
    # Sources that state values follow the place to its new revision, so the moderation queue can still approve them.
    # Approved ones follow only while the facts stay as they were.
    facts_changed = any(before_snap[field] != getattr(poi, field) for field in REQUIRED_FIELDS["poi"])
    for item in evidence:
        if item.proposed_values and item.target_revision == old_revision and not (facts_changed and item.verification_status == "verified"):
            item.target_revision = poi.data_revision
    # Promote pending evidence submitted for this revision if admin verified.
    # A source that proposes values is approved only in the moderation queue, which also applies them.
    if poi.verification_status == "verified":
        for pending_ev in evidence:
            if pending_ev.verification_status != "pending" or pending_ev.proposed_values:
                continue
            pending_ev.verification_status = "verified"
            pending_ev.reviewed_by = actor_id
            pending_ev.reviewed_at = datetime.now(timezone.utc)
            pending_ev.target_revision = poi.data_revision

    q_res = compute_poi_quality_score(db, poi)
    if poi.verification_status == "verified" and not q_res["operationally_verified"]:
        # Missing required fields / unexpired evidence cannot be stamped verified!
        # A place visitors told about stays one instead of leaving the site.
        poi.verification_status = "community" if old_status == "community" else "pending_review"
        q_res = compute_poi_quality_score(db, poi)

    poi.quality_score = q_res["score"]
    poi.quality_version = q_res["formula_version"]
    poi.quality_breakdown = q_res["components"]

    # Archive any previous published POIVersion rows so ONLY 1 published version is active!
    for prev_v in db.scalars(
        select(POIVersion).where(POIVersion.poi_id == poi.id, POIVersion.status == "published")
    ).all():
        prev_v.status = "archived"

    after_snap = _poi_snapshot_dict(poi)
    if target_ver is not None:
        target_ver.status = "published"
        target_ver.snapshot = after_snap
        target_ver.diff_from_prev = _compute_snapshot_diff(before_snap, after_snap)
        target_ver.approved_by = actor_id
        target_ver.catalog_version = new_cat_ver
        target_ver.reason = req.reason
        pub_ver_num = target_ver.version_number
    else:
        max_ver = db.scalar(select(func.max(POIVersion.version_number)).where(POIVersion.poi_id == poi.id)) or 0
        pub_ver_num = max(max_ver, poi.published_version) + 1
        db.add(
            POIVersion(
                id=str(uuid4()),
                poi_id=poi.id,
                version_number=pub_ver_num,
                status="published",
                snapshot=after_snap,
                diff_from_prev=_compute_snapshot_diff(before_snap, after_snap),
                reason=req.reason,
                catalog_version=new_cat_ver,
                created_by=actor_id,
                approved_by=actor_id,
            )
        )
    poi.published_version = pub_ver_num

    coord_moved = geodesic_distance_meters(old_lat, old_lon, poi.latitude, poi.longitude) > 0.5
    outbox_ev = CatalogOutboxEvent(
        id=str(uuid4()),
        event_type="PoiPublished",
        aggregate_type="poi",
        aggregate_id=poi.id,
        catalog_version=new_cat_ver,
        boundary_version=poi.boundary_version,
        old_h3_r9=old_r9,
        new_h3_r9=new_r9,
        payload={
            "poi_id": poi.id,
            "published_version": pub_ver_num,
            "data_revision": poi.data_revision,
            "coordinates_moved": coord_moved,
            "old_h3_r9": old_r9,
            "new_h3_r9": new_r9,
            "ward_code": poi.ward_code,
        },
        idempotency_key=f"poi-pub:{poi.id}:rev{poi.data_revision}:v{pub_ver_num}",
        status="pending",
    )
    db.add(outbox_ev)
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="catalog.poi.published",
            target_type="poi",
            target_id=poi.id,
            details={
                "published_version": pub_ver_num,
                "data_revision": poi.data_revision,
                "catalog_version": new_cat_ver,
                "old_h3_r9": old_r9,
                "new_h3_r9": new_r9,
                "quality_score": poi.quality_score,
                "reason": req.reason,
            },
        )
    )
    db.commit()
    return {
        "poi_id": poi.id,
        "catalog_status": poi.catalog_status,
        "published_version": poi.published_version,
        "data_revision": poi.data_revision,
        "catalog_version": poi.data_version,
        "verification_status": poi.verification_status,
        "h3_r9": poi.h3_r9,
        "h3_r8": poi.h3_r8,
        "ward_code": poi.ward_code,
        "quality_score": poi.quality_score,
        "outbox_event_id": outbox_ev.id,
    }


def rollback_poi_version(
    db: Session,
    poi_id: str,
    req: POIRollbackRequest,
    *,
    actor_id: str | None = None,
) -> dict:
    """Rollback POI to an earlier version by creating a new version (immutable history)."""
    poi = db.scalars(select(POI).options(selectinload(POI.entrances)).where(POI.id == poi_id)).first()
    if poi is None:
        raise LookupError(f"POI not found: {poi_id}")
    if req.expected_revision != poi.data_revision:
        raise OptimisticLockConflictError(
            f"Optimistic lock conflict: expected {req.expected_revision}, actual {poi.data_revision}"
        )

    target = db.scalars(
        select(POIVersion).where(
            POIVersion.poi_id == poi.id,
            POIVersion.version_number == req.target_version_number,
        )
    ).first()
    if target is None:
        raise LookupError(f"Target version {req.target_version_number} not found for POI {poi.id}")

    snap = target.snapshot or {}
    before_snap = _poi_snapshot_dict(poi)
    old_r9 = poi.h3_r9
    lat, lon = validate_lat_lon(float(snap.get("latitude", poi.latitude)), float(snap.get("longitude", poi.longitude)))

    poi.name = str(snap.get("name", poi.name))
    poi.aliases = list(snap.get("aliases", poi.aliases or []))
    poi.category = str(snap.get("category", poi.category))
    poi.latitude = lat
    poi.longitude = lon
    poi.geom = _point_geom_value(db, lon, lat)
    poi.address = str(snap.get("address", poi.address or ""))
    poi.description = str(snap.get("description", poi.description or ""))
    poi.opening_hours = snap.get("opening_hours", poi.opening_hours)
    poi.structured_hours = dict(snap.get("structured_hours") or {})
    poi.ticket_info = snap.get("ticket_info", poi.ticket_info)
    poi.tags = list(snap.get("tags", poi.tags or []))

    new_r9 = lat_lon_to_cell(lat, lon, 9)
    assign = assign_point_to_admin_unit(db, lat, lon)
    poi.h3_r9 = new_r9
    poi.h3_r8 = cell_to_parent(new_r9, 8)
    poi.admin_unit_id = assign.admin_unit_id
    poi.ward_code = assign.ward_code
    poi.boundary_version = assign.boundary_version
    poi.boundary_ambiguous = assign.boundary_ambiguous

    poi.data_revision = (poi.data_revision or 1) + 1
    new_cat_ver = f"catalog-v{poi.data_revision}"
    poi.data_version = new_cat_ver

    for prev_v in db.scalars(
        select(POIVersion).where(POIVersion.poi_id == poi.id, POIVersion.status == "published")
    ).all():
        prev_v.status = "rolled_back"

    max_ver = db.scalar(select(func.max(POIVersion.version_number)).where(POIVersion.poi_id == poi.id)) or 0
    new_ver_num = max(max_ver, poi.published_version) + 1
    after_snap = _poi_snapshot_dict(poi)

    db.add(
        POIVersion(
            id=str(uuid4()),
            poi_id=poi.id,
            version_number=new_ver_num,
            status="published",
            snapshot=after_snap,
            diff_from_prev=_compute_snapshot_diff(before_snap, after_snap),
            reason=f"Rollback to v{req.target_version_number}: {req.reason}",
            catalog_version=new_cat_ver,
            created_by=actor_id,
            approved_by=actor_id,
        )
    )
    poi.published_version = new_ver_num

    outbox_ev = CatalogOutboxEvent(
        id=str(uuid4()),
        event_type="PoiPublished",
        aggregate_type="poi",
        aggregate_id=poi.id,
        catalog_version=new_cat_ver,
        boundary_version=poi.boundary_version,
        old_h3_r9=old_r9,
        new_h3_r9=new_r9,
        payload={
            "poi_id": poi.id,
            "rolled_back_to": req.target_version_number,
            "new_published_version": new_ver_num,
            "coordinates_moved": old_r9 != new_r9,
            "reason": req.reason,
        },
        idempotency_key=f"poi-rollback:{poi.id}:rev{poi.data_revision}:v{new_ver_num}",
        status="pending",
    )
    db.add(outbox_ev)
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="catalog.poi.rolled_back",
            target_type="poi",
            target_id=poi.id,
            details={
                "target_version_number": req.target_version_number,
                "new_version_number": new_ver_num,
                "reason": req.reason,
            },
        )
    )
    db.commit()
    return {
        "poi_id": poi.id,
        "rolled_back_to": req.target_version_number,
        "published_version": new_ver_num,
        "data_revision": poi.data_revision,
        "catalog_version": new_cat_ver,
        "outbox_event_id": outbox_ev.id,
    }


def list_poi_versions(db: Session, poi_id: str) -> list[dict]:
    rows = db.scalars(
        select(POIVersion).where(POIVersion.poi_id == poi_id).order_by(POIVersion.version_number.desc())
    ).all()
    return [
        {
            "id": r.id,
            "poi_id": r.poi_id,
            "version_number": r.version_number,
            "status": r.status,
            "catalog_version": r.catalog_version,
            "reason": r.reason,
            "diff_from_prev": r.diff_from_prev,
            "snapshot": r.snapshot,
            "created_by": r.created_by,
            "approved_by": r.approved_by,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Anonymous Priority Scoring & MapOps Task Assignment
# ---------------------------------------------------------------------------


def compute_scope_priority(
    db: Session,
    *,
    h3_cells: list[str] | None = None,
    poi_id: str | None = None,
    weights: dict[str, float] | None = None,
) -> dict:
    """Compute priority score using anonymous traffic, itinerary dependencies, staleness & missing fields."""
    w = dict(DEFAULT_PRIORITY_WEIGHTS)
    if weights:
        w.update(weights)

    if poi_id:
        pois = [p for p in [db.get(POI, poi_id)] if p is not None]
    elif h3_cells:
        pois = db.scalars(select(POI).where(POI.h3_r9.in_(h3_cells))).all()
    else:
        pois = []

    if not pois:
        return {
            "priority": 40.0,
            "breakdown": {"anonymous_views": 0, "dependent_itineraries": 0, "staleness_days": 0.0, "missing_fields": 0},
            "weights": w,
        }

    p_ids = [p.id for p in pois]
    # Anonymous page views only (`PageView` stores hashed visitor_hash, zero PII!)
    anon_views = (
        db.scalar(
            select(func.count(PageView.id)).where(
                PageView.entity_type == "place",
                PageView.entity_id.in_(p_ids),
            )
        )
        or 0
    )
    dep_itins = (
        db.scalar(
            select(func.count(func.distinct(ItineraryStop.itinerary_id))).where(ItineraryStop.poi_id.in_(p_ids))
        )
        or 0
    )

    now = datetime.now(timezone.utc)
    max_stale_days = 0.0
    missing_cnt = 0
    for p in pois:
        if p.updated_at:
            u = p.updated_at.replace(tzinfo=timezone.utc) if p.updated_at.tzinfo is None else p.updated_at
            max_stale_days = max(max_stale_days, (now - u).total_seconds() / 86400.0)
        if not (p.address or "").strip():
            missing_cnt += 1
        if not has_known_hours(p.structured_hours, p.opening_hours):
            missing_cnt += 1
        if not (p.source_url or "").strip():
            missing_cnt += 1

    norm_views = min(100.0, anon_views * 5.0)
    norm_itins = min(100.0, dep_itins * 15.0)
    norm_stale = min(100.0, (max_stale_days / 180.0) * 100.0)
    norm_missing = min(100.0, missing_cnt * 18.0)

    score = round(
        w["anonymous_views"] * norm_views
        + w["dependent_itineraries"] * norm_itins
        + w["staleness_days"] * norm_stale
        + w["missing_fields"] * norm_missing,
        2,
    )
    return {
        "priority": max(10.0, min(100.0, score)),
        "breakdown": {
            "anonymous_views": int(anon_views),
            "dependent_itineraries": int(dep_itins),
            "staleness_days": round(max_stale_days, 1),
            "missing_fields": missing_cnt,
        },
        "weights": w,
    }


def create_mapops_task(
    db: Session,
    req: MapOpsTaskCreateRequest,
    *,
    actor_id: str | None = None,
) -> MapOpsTask:
    """Create territory/H3 work package enforcing zero overlapping open cell scopes."""
    active_statuses = ["open", "in_progress", "in_review"]
    cells = sorted({c.strip().lower() for c in req.h3_cells if c.strip()})

    if req.scope_type in {"h3_cluster", "cell_unit_intersection"} and not cells:
        raise ValueError("h3_cells must be non-empty for cell/territory assignments")
    if req.scope_type == "poi_record" and not req.poi_id:
        raise ValueError("poi_id is required for poi_record assignments")

    open_tasks = db.scalars(select(MapOpsTask).where(MapOpsTask.status.in_(active_statuses))).all()
    for existing in open_tasks:
        if req.scope_type == "poi_record" and existing.scope_type == "poi_record" and existing.poi_id == req.poi_id:
            raise TaskScopeConflictError(f"POI {req.poi_id} already has active task {existing.id}")
        if cells and existing.h3_cells:
            overlap_cells = set(cells) & set(existing.h3_cells)
            if overlap_cells:
                # For cell_unit_intersection with explicit_intersection border rule, two different wards may split a border cell
                same_unit_or_global = (
                    req.scope_type == "h3_cluster"
                    or existing.scope_type == "h3_cluster"
                    or req.admin_unit_id == existing.admin_unit_id
                    or req.border_rule != "explicit_intersection"
                )
                if same_unit_or_global:
                    raise TaskScopeConflictError(
                        f"Active task {existing.id} already claims overlapping H3 cells: {sorted(overlap_cells)}"
                    )

    prio = compute_scope_priority(db, h3_cells=cells, poi_id=req.poi_id)
    scope_key = (
        f"poi:{req.poi_id}"
        if req.scope_type == "poi_record"
        else f"{req.admin_unit_id or 'all'}:{','.join(cells[:4])}"
    )[:160]

    now_iso = datetime.now(timezone.utc).isoformat()
    task = MapOpsTask(
        id=str(uuid4()),
        title=req.title.strip(),
        scope_type=req.scope_type,
        scope_key=scope_key,
        h3_cells=cells,
        admin_unit_id=req.admin_unit_id,
        poi_id=req.poi_id,
        boundary_version=req.boundary_version,
        border_rule=req.border_rule,
        missing_fields_focus=list(req.missing_fields_focus),
        assignee_id=req.assignee_id,
        reviewer_id=req.reviewer_id,
        priority=prio["priority"],
        priority_breakdown=prio["breakdown"],
        status="open",
        deadline=req.deadline,
        audit_trail=[{"at": now_iso, "actor_id": actor_id, "event": "created", "assignee_id": req.assignee_id}],
    )
    db.add(task)
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="catalog.mapops_task.created",
            target_type="mapops_task",
            target_id=task.id,
            details={"scope_type": task.scope_type, "cells": cells, "priority": task.priority},
        )
    )
    db.commit()
    db.refresh(task)
    return task


def update_mapops_task(
    db: Session,
    task_id: str,
    req: MapOpsTaskUpdateRequest,
    *,
    actor_id: str | None = None,
) -> MapOpsTask:
    task = db.get(MapOpsTask, task_id)
    if task is None:
        raise LookupError(f"MapOps task not found: {task_id}")

    trail = list(task.audit_trail or [])
    changes: dict = {}
    if req.assignee_id is not None and req.assignee_id != task.assignee_id:
        changes["assignee_id"] = {"from": task.assignee_id, "to": req.assignee_id}
        task.assignee_id = req.assignee_id
    if req.reviewer_id is not None and req.reviewer_id != task.reviewer_id:
        changes["reviewer_id"] = {"from": task.reviewer_id, "to": req.reviewer_id}
        task.reviewer_id = req.reviewer_id
    if req.status is not None and req.status != task.status:
        changes["status"] = {"from": task.status, "to": req.status}
        task.status = req.status
    if req.deadline is not None:
        task.deadline = req.deadline
        changes["deadline"] = req.deadline.isoformat()

    trail.append(
        {
            "at": datetime.now(timezone.utc).isoformat(),
            "actor_id": actor_id,
            "changes": changes,
            "note": req.note,
        }
    )
    task.audit_trail = trail
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="catalog.mapops_task.updated",
            target_type="mapops_task",
            target_id=task.id,
            details={"changes": changes, "note": req.note},
        )
    )
    db.commit()
    db.refresh(task)
    return task


def list_mapops_tasks(db: Session, *, status: str | None = None, assignee_id: str | None = None) -> list[dict]:
    stmt = select(MapOpsTask).order_by(MapOpsTask.priority.desc(), MapOpsTask.created_at.desc())
    if status:
        stmt = stmt.where(MapOpsTask.status == status)
    if assignee_id:
        stmt = stmt.where(MapOpsTask.assignee_id == assignee_id)
    rows = db.scalars(stmt).all()
    return [
        {
            "id": t.id,
            "title": t.title,
            "scope_type": t.scope_type,
            "scope_key": t.scope_key,
            "h3_cells": t.h3_cells,
            "admin_unit_id": t.admin_unit_id,
            "poi_id": t.poi_id,
            "boundary_version": t.boundary_version,
            "border_rule": t.border_rule,
            "missing_fields_focus": t.missing_fields_focus,
            "assignee_id": t.assignee_id,
            "reviewer_id": t.reviewer_id,
            "priority": t.priority,
            "priority_breakdown": t.priority_breakdown,
            "status": t.status,
            "deadline": t.deadline.isoformat() if t.deadline else None,
            "audit_trail": t.audit_trail,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t in rows
    ]


# ---------------------------------------------------------------------------
# Spatial Coverage Metric & Anti-Double-Count KPI
# ---------------------------------------------------------------------------


def compute_spatial_coverage(
    db: Session,
    *,
    boundary_version: str | None = None,
) -> dict:
    """Compute `valid_r9_cells / eligible_r9_cells` per ward and deduplicated pilot union."""
    b_ver = active_boundary_version(db, boundary_version)
    if not b_ver:
        return {"boundary_version": None, "units": [], "overall": {}}

    lookup_rows = db.execute(
        select(AdminH3Lookup, AdministrativeUnit)
        .join(AdministrativeUnit, AdministrativeUnit.id == AdminH3Lookup.admin_unit_id)
        .where(AdminH3Lookup.boundary_version == b_ver, AdminH3Lookup.resolution == 9)
    ).all()

    valid_pois = db.scalars(
        select(POI).where(
            POI.catalog_status == "published",
            POI.boundary_version == b_ver,
        )
    ).all()
    covered_cells_by_unit: dict[str, set[str]] = {}
    global_covered_cells: set[str] = set()
    for p in valid_pois:
        c = p.h3_r9 or lat_lon_to_cell(p.latitude, p.longitude, 9)
        global_covered_cells.add(c)
        if p.admin_unit_id:
            covered_cells_by_unit.setdefault(p.admin_unit_id, set()).add(c)

    unit_buckets: dict[str, dict] = {}
    global_eligible_cells: set[str] = set()
    global_excluded_cells: dict[str, str] = {}

    for l_row, u_row in lookup_rows:
        b = unit_buckets.setdefault(
            u_row.id,
            {
                "admin_unit_id": u_row.id,
                "code": u_row.code,
                "name": u_row.name,
                "eligible_cells": set(),
                "excluded_cells": {},
            },
        )
        if l_row.eligible_for_coverage:
            b["eligible_cells"].add(l_row.h3_cell)
            global_eligible_cells.add(l_row.h3_cell)
        else:
            reason = l_row.exclusion_reason or "non_buildable"
            b["excluded_cells"][l_row.h3_cell] = reason
            global_excluded_cells[l_row.h3_cell] = reason

    unit_reports: list[dict] = []
    for u_id, b in sorted(unit_buckets.items(), key=lambda kv: kv[1]["code"]):
        elig: set[str] = b["eligible_cells"]
        # A cell in ward W counts as covered if it is eligible in W and holds >= 1 published POI assigned to W (or inside cell)
        valid_in_unit = elig & (covered_cells_by_unit.get(u_id, set()) | global_covered_cells)
        denom = len(elig)
        ratio = round(len(valid_in_unit) / denom, 4) if denom > 0 else 0.0
        unit_reports.append(
            {
                "admin_unit_id": u_id,
                "ward_code": b["code"],
                "ward_name": b["name"],
                "valid_r9_cells": len(valid_in_unit),
                "eligible_r9_cells": denom,
                "excluded_r9_cells": len(b["excluded_cells"]),
                "exclusion_reasons": sorted(set(b["excluded_cells"].values())),
                "coverage_ratio": ratio,
            }
        )

    dedup_valid = global_eligible_cells & global_covered_cells
    dedup_denom = len(global_eligible_cells)
    return {
        "boundary_version": b_ver,
        "denominator_definition": (
            "Unique R9 hexagonal cells intersecting active valid administrative polygons, "
            "excluding non-buildable river/canal waterway cells."
        ),
        "units": unit_reports,
        "overall_deduplicated": {
            "valid_r9_cells": len(dedup_valid),
            "eligible_r9_cells": dedup_denom,
            "excluded_r9_cells": len(global_excluded_cells),
            "coverage_ratio": round(len(dedup_valid) / dedup_denom, 4) if dedup_denom > 0 else 0.0,
        },
    }


def compute_mapops_kpi(
    db: Session,
    *,
    period_key: str = "2026-12",
    boundary_version: str | None = None,
    lock_period: bool = False,
    weights: dict[str, float] | None = None,
) -> dict:
    """Compute deduplicated KPI leaderboard; repeated edits on same POI/cell never double-count."""
    b_ver = active_boundary_version(db, boundary_version) or "hcmc-pilot-2026.1"
    w = dict(DEFAULT_KPI_WEIGHTS)
    if weights:
        w.update(weights)

    locked_rows = db.scalars(
        select(MapOpsKpiSnapshot).where(
            MapOpsKpiSnapshot.period_key == period_key,
            MapOpsKpiSnapshot.boundary_version == b_ver,
            MapOpsKpiSnapshot.locked.is_(True),
        )
    ).all()
    if locked_rows:
        return {
            "period_key": period_key,
            "boundary_version": b_ver,
            "locked": True,
            "leaderboard": [
                {
                    "actor_id": r.actor_id,
                    "approved_pois_count": r.approved_pois_count,
                    "avg_quality_score": r.avg_quality_score,
                    "new_covered_cells_count": r.new_covered_cells_count,
                    "kpi_score": r.kpi_score,
                    "explanation": r.explanation,
                }
                for r in sorted(locked_rows, key=lambda x: -x.kpi_score)
            ],
        }

    # Count each approved published POI at most ONCE (credited to latest approved_by or created_by actor)
    pub_versions = db.scalars(
        select(POIVersion).where(POIVersion.status == "published").order_by(POIVersion.version_number.desc())
    ).all()
    poi_credit_actor: dict[str, str] = {}
    for pv in pub_versions:
        if pv.poi_id not in poi_credit_actor:
            poi_credit_actor[pv.poi_id] = pv.approved_by or pv.created_by or "system_seed"

    published_pois = db.scalars(select(POI).where(POI.catalog_status == "published")).all()
    actor_pois: dict[str, list[POI]] = {}
    claimed_cells_globally: set[str] = set()
    actor_unique_cells: dict[str, set[str]] = {}

    # Deterministic ordering by POI created_at so each newly covered R9 cell is credited at most ONCE globally!
    for p in sorted(published_pois, key=lambda item: (item.created_at or datetime.min.replace(tzinfo=timezone.utc), item.id)):
        actor = poi_credit_actor.get(p.id, "system_seed")
        actor_pois.setdefault(actor, []).append(p)
        cell = p.h3_r9 or lat_lon_to_cell(p.latitude, p.longitude, 9)
        if cell not in claimed_cells_globally:
            claimed_cells_globally.add(cell)
            actor_unique_cells.setdefault(actor, set()).add(cell)

    cat_ver = published_pois[0].data_version if published_pois else "v1"
    leaderboard: list[dict] = []

    for actor, p_list in actor_pois.items():
        unique_poi_ids = {p.id for p in p_list}
        q_vals = [p.quality_score if p.quality_score is not None else compute_poi_quality_score(db, p)["score"] for p in p_list]
        avg_q = round(sum(q_vals) / max(1, len(q_vals)), 2)
        new_cells = len(actor_unique_cells.get(actor, set()))
        kpi_val = round(
            len(unique_poi_ids) * w["quality_weight"] * (avg_q / 100.0) + new_cells * w["coverage_weight"],
            2,
        )
        expl = {
            "formula": "approved_pois * quality_weight * (avg_quality_score / 100) + new_covered_cells * coverage_weight",
            "deduplicated_poi_ids_count": len(unique_poi_ids),
            "deduplicated_r9_cells_count": new_cells,
            "weights": w,
        }
        leaderboard.append(
            {
                "actor_id": actor,
                "approved_pois_count": len(unique_poi_ids),
                "avg_quality_score": avg_q,
                "new_covered_cells_count": new_cells,
                "kpi_score": kpi_val,
                "explanation": expl,
            }
        )

        snap = db.scalars(
            select(MapOpsKpiSnapshot).where(
                MapOpsKpiSnapshot.period_key == period_key,
                MapOpsKpiSnapshot.actor_id == actor,
                MapOpsKpiSnapshot.boundary_version == b_ver,
            )
        ).first()
        if snap is None:
            db.add(
                MapOpsKpiSnapshot(
                    id=str(uuid4()),
                    period_key=period_key,
                    actor_id=actor,
                    boundary_version=b_ver,
                    catalog_version=cat_ver,
                    approved_pois_count=len(unique_poi_ids),
                    avg_quality_score=avg_q,
                    new_covered_cells_count=new_cells,
                    kpi_score=kpi_val,
                    formula_config=w,
                    explanation=expl,
                    locked=lock_period,
                )
            )
        elif not snap.locked:
            snap.approved_pois_count = len(unique_poi_ids)
            snap.avg_quality_score = avg_q
            snap.new_covered_cells_count = new_cells
            snap.kpi_score = kpi_val
            snap.formula_config = w
            snap.explanation = expl
            snap.locked = lock_period

    db.commit()
    leaderboard.sort(key=lambda x: -x["kpi_score"])
    return {
        "period_key": period_key,
        "boundary_version": b_ver,
        "locked": lock_period,
        "leaderboard": leaderboard,
    }


# ---------------------------------------------------------------------------
# Dashboard, CSV Export & Pilot Dataset Manifest
# ---------------------------------------------------------------------------


def build_catalog_dashboard(db: Session, *, boundary_version: str | None = None) -> dict:
    """Comprehensive GeoAI Admin & MapOps operational dashboard."""
    b_ver = active_boundary_version(db, boundary_version)
    pois = db.scalars(
        select(POI).options(selectinload(POI.entrances), selectinload(POI.experiences).selectinload(Experience.slots))
    ).all()
    pub_pois = [p for p in pois if p.catalog_status == "published"]
    draft_pois = [p for p in pois if p.catalog_status != "published"]

    verified_cnt = sum(1 for p in pub_pois if p.verification_status == "verified")
    simulated_cnt = sum(1 for p in pub_pois if p.verification_status in {"simulated", "mock"})
    unverified_cnt = len(pub_pois) - verified_cnt - simulated_cnt

    missing_hours_cnt = sum(1 for p in pub_pois if not has_known_hours(p.structured_hours, p.opening_hours))
    missing_entrance_cnt = sum(
        1 for p in pub_pois if not any(e.active and e.deleted_at is None for e in (p.entrances or []))
    )
    missing_address_cnt = sum(1 for p in pub_pois if not (p.address or "").strip())
    missing_source_cnt = sum(1 for p in pub_pois if not (p.source_url or p.source_attribution))
    ambiguous_border_cnt = sum(1 for p in pub_pois if p.boundary_ambiguous)

    experiences = db.scalars(select(Experience).options(selectinload(Experience.slots))).all()
    exps_with_confirmed_slots = sum(
        1
        for exp in experiences
        if any(s.status in {"open", "available"} and (s.available_reported or s.capacity_total or 0) > 0 for s in exp.slots)
    )
    total_open_slots = db.scalar(
        select(func.count(ExperienceSlot.id)).where(ExperienceSlot.status.in_(["open", "available"]))
    ) or 0

    pending_versions = db.scalar(
        select(func.count(POIVersion.id)).where(POIVersion.status.in_(["draft", "pending_review"]))
    ) or 0
    pending_duplicates = db.scalar(
        select(func.count(DuplicateCandidate.id)).where(DuplicateCandidate.status == "pending")
    ) or 0
    open_tasks = db.scalar(
        select(func.count(MapOpsTask.id)).where(MapOpsTask.status.in_(["open", "in_progress", "in_review"]))
    ) or 0
    pending_outbox = db.scalar(
        select(func.count(CatalogOutboxEvent.id)).where(CatalogOutboxEvent.status == "pending")
    ) or 0

    coverage = compute_spatial_coverage(db, boundary_version=b_ver)
    denom = max(1, len(pub_pois))
    cat_ver = pub_pois[0].data_version if pub_pois else "v1"

    return {
        "catalog_version": cat_ver,
        "boundary_version": b_ver,
        "poi_counts": {
            "total_published": len(pub_pois),
            "draft_or_archived": len(draft_pois),
            "real_verified": verified_cnt,
            "simulated_or_demo": simulated_cnt,
            "unverified_or_pending": unverified_cnt,
        },
        "experience_slot_health": {
            "total_experiences": len(experiences),
            "experiences_with_active_slots": exps_with_confirmed_slots,
            "total_open_slots": int(total_open_slots),
        },
        "missing_field_rates": {
            "missing_hours_count": missing_hours_cnt,
            "missing_hours_rate": round(missing_hours_cnt / denom, 4),
            "missing_entrance_count": missing_entrance_cnt,
            "missing_entrance_rate": round(missing_entrance_cnt / denom, 4),
            "missing_address_count": missing_address_cnt,
            "missing_address_rate": round(missing_address_cnt / denom, 4),
            "missing_source_count": missing_source_cnt,
            "missing_source_rate": round(missing_source_cnt / denom, 4),
            "boundary_ambiguous_count": ambiguous_border_cnt,
        },
        "queues": {
            "pending_poi_versions": int(pending_versions),
            "pending_duplicate_candidates": int(pending_duplicates),
            "open_mapops_tasks": int(open_tasks),
            "pending_outbox_events": int(pending_outbox),
        },
        "spatial_coverage": coverage,
    }


def export_catalog_dashboard_csv(db: Session, *, boundary_version: str | None = None) -> str:
    """Versioned CSV export of administrative coverage & POI quality metrics."""
    dash = build_catalog_dashboard(db, boundary_version=boundary_version)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "catalog_version",
            "boundary_version",
            "ward_code",
            "ward_name",
            "valid_r9_cells",
            "eligible_r9_cells",
            "excluded_r9_cells",
            "coverage_ratio",
            "total_published_pois",
            "real_verified_pois",
            "simulated_pois",
            "missing_hours_count",
            "missing_entrance_count",
        ]
    )
    counts = dash["poi_counts"]
    miss = dash["missing_field_rates"]
    units = dash["spatial_coverage"].get("units") or []
    if not units:
        writer.writerow(
            [
                dash["catalog_version"],
                dash["boundary_version"] or "none",
                "ALL",
                "Pilot Overall",
                0,
                0,
                0,
                0.0,
                counts["total_published"],
                counts["real_verified"],
                counts["simulated_or_demo"],
                miss["missing_hours_count"],
                miss["missing_entrance_count"],
            ]
        )
    else:
        for u in units:
            writer.writerow(
                [
                    dash["catalog_version"],
                    dash["boundary_version"],
                    u["ward_code"],
                    u["ward_name"],
                    u["valid_r9_cells"],
                    u["eligible_r9_cells"],
                    u["excluded_r9_cells"],
                    u["coverage_ratio"],
                    counts["total_published"],
                    counts["real_verified"],
                    counts["simulated_or_demo"],
                    miss["missing_hours_count"],
                    miss["missing_entrance_count"],
                ]
            )
    return buf.getvalue()


def inspect_poi_dependents(db: Session, poi_id: str) -> dict:
    """Return itineraries and bookings referencing `poi_id` (used by impact preview & outbox)."""
    stop_rows = db.scalars(select(ItineraryStop).where(ItineraryStop.poi_id == poi_id)).all()
    itin_ids = sorted({s.itinerary_id for s in stop_rows})
    itins = db.scalars(select(Itinerary).where(Itinerary.id.in_(itin_ids))).all() if itin_ids else []

    exp_ids = list(db.scalars(select(Experience.id).where(Experience.poi_id == poi_id)).all())
    bookings = (
        db.scalars(select(Booking).where(Booking.experience_id.in_(exp_ids))).all() if exp_ids else []
    )
    confirmed_bookings = [b for b in bookings if b.status == "confirmed"]
    pending_bookings = [b for b in bookings if b.status in {"pending_provider", "awaiting_payment"}]

    return {
        "poi_id": poi_id,
        "dependent_itinerary_count": len(itins),
        "dependent_itinerary_ids": [i.id for i in itins],
        "confirmed_booking_count": len(confirmed_bookings),
        "confirmed_booking_ids": [b.id for b in confirmed_bookings],
        "pending_booking_count": len(pending_bookings),
    }
