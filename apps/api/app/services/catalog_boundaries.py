"""M1-08, M1-10, M1-33..36, M1-38..40: Administrative units, versioned boundaries & H3 lookup builder."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from uuid import uuid4

from geoalchemy2.elements import WKTElement
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.entities import (
    POI,
    AdminH3Lookup,
    AdministrativeBoundary,
    AdministrativeUnit,
    AdministrativeUnitMapping,
    AuditLog,
    CatalogOutboxEvent,
)
from app.schemas.m1_catalog import BoundaryImportRequest, HistoricalRemapRequest
from app.services.catalog_h3_geometry import (
    cell_to_lat_lon,
    cell_to_parent,
    cells_covering_bbox,
    classify_cell_against_multipolygon,
    extract_multipolygon,
    lat_lon_to_cell,
    point_in_multipolygon_detail,
    polygons_overlap,
    validate_lat_lon,
    validate_polygon_geojson,
)

DEFAULT_PILOT_BOUNDARY_VERSION = "hcmc-pilot-2026.1"
DEFAULT_MERGER_MAPPING_VERSION = "nq-2025-hcmc-q1-merger"


@dataclass(frozen=True, slots=True)
class SpatialUnitAssignment:
    admin_unit_id: str | None
    ward_code: str | None
    ward_name: str | None
    boundary_version: str | None
    boundary_ambiguous: bool
    matched_unit_codes: list[str]
    reason: str


def normalize_vn_name(text: str) -> str:
    raw = unicodedata.normalize("NFKD", (text or "").strip().casefold())
    stripped = "".join(ch for ch in raw if not unicodedata.combining(ch)).replace("đ", "d")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", stripped).split())


def _rect_polygon_geojson(min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> dict:
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [min_lon, min_lat],
                [max_lon, min_lat],
                [max_lon, max_lat],
                [min_lon, max_lat],
                [min_lon, min_lat],
            ]
        ],
    }


PILOT_4_WARDS_SPEC: tuple[dict, ...] = (
    {
        "code": "07901001",
        "name": "Phường Tân Định",
        "geojson": _rect_polygon_geojson(106.6845, 10.7845, 106.7095, 10.7972),
        "non_buildable_boxes": [],
    },
    {
        "code": "07901002",
        "name": "Phường Sài Gòn",
        "geojson": _rect_polygon_geojson(106.6975, 10.7685, 106.7155, 10.7845),
        # Saigon River eastern water strip excluded from terrestrial POI coverage denominator (M1-54)
        "non_buildable_boxes": [(10.7700, 106.7132, 10.7845, 106.7155, "saigon_river_waterway")],
    },
    {
        "code": "07901003",
        "name": "Phường Bến Thành",
        "geojson": _rect_polygon_geojson(106.6815, 10.7685, 106.6975, 10.7845),
        "non_buildable_boxes": [],
    },
    {
        "code": "07901004",
        "name": "Phường Cầu Ông Lãnh",
        "geojson": _rect_polygon_geojson(106.6815, 10.7530, 106.7090, 10.7685),
        "non_buildable_boxes": [(10.7530, 106.7062, 10.7590, 106.7090, "ben_nghe_canal_waterway")],
    },
)

HISTORICAL_PRE_MERGER_WARDS: tuple[tuple[str, str, list[tuple[str, str, float]]], ...] = (
    ("07926755", "Phường Tân Định (cũ)", [("07901001", "merged_into", 1.0)]),
    (
        "07926752",
        "Phường Đa Kao (cũ)",
        [("07901001", "split_from", 0.45), ("07901002", "split_from", 0.55)],
    ),
    ("07926734", "Phường Bến Nghé (cũ)", [("07901002", "merged_into", 1.0)]),
    ("07926737", "Phường Bến Thành (cũ)", [("07901003", "merged_into", 1.0)]),
    ("07926743", "Phường Phạm Ngũ Lão (cũ)", [("07901003", "merged_into", 1.0)]),
    (
        "07926740",
        "Phường Nguyễn Thái Bình (cũ)",
        [("07901002", "split_from", 0.35), ("07901004", "split_from", 0.65)],
    ),
    ("07926746", "Phường Cầu Ông Lãnh (cũ)", [("07901004", "merged_into", 1.0)]),
    ("07926749", "Phường Cô Giang (cũ)", [("07901004", "merged_into", 1.0)]),
    ("07926758", "Phường Nguyễn Cư Trinh (cũ)", [("07901004", "merged_into", 1.0)]),
    ("07926761", "Phường Cầu Kho (cũ)", [("07901004", "merged_into", 1.0)]),
)


def _boundary_geom_value(db: Session, wkt_str: str):
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        return WKTElement(wkt_str, srid=4326)
    return wkt_str


def active_boundary_version(db: Session, requested_version: str | None = None) -> str | None:
    if requested_version:
        return requested_version
    row = db.scalars(
        select(AdministrativeBoundary.boundary_version)
        .where(
            AdministrativeBoundary.is_active.is_(True),
            AdministrativeBoundary.validation_status != "quarantined_invalid",
        )
        .order_by(AdministrativeBoundary.created_at.desc())
        .limit(1)
    ).first()
    return row


def ensure_pilot_boundaries_seeded(
    db: Session,
    *,
    boundary_version: str = DEFAULT_PILOT_BOUNDARY_VERSION,
    rebuild_lookup: bool = True,
) -> dict:
    """Idempotently seed HCMC province, 4 post-merger pilot wards, historical Quận 1 wards & mappings."""
    hcmc = db.scalars(select(AdministrativeUnit).where(AdministrativeUnit.code == "079")).first()
    if hcmc is None:
        hcmc = AdministrativeUnit(
            id="unit-hcmc-079",
            code="079",
            name="Thành phố Hồ Chí Minh",
            normalized_name=normalize_vn_name("Thành phố Hồ Chí Minh"),
            level="province",
            parent_id=None,
            status="active",
            valid_from=date(1976, 7, 2),
            source_name="gso_vn_admin",
        )
        db.add(hcmc)
        db.flush()

    q1_hist = db.scalars(select(AdministrativeUnit).where(AdministrativeUnit.code == "079760")).first()
    if q1_hist is None:
        q1_hist = AdministrativeUnit(
            id="unit-hcmc-q1-historical",
            code="079760",
            name="Quận 1 (lịch sử trước sáp nhập)",
            normalized_name=normalize_vn_name("Quan 1"),
            level="district",
            parent_id=hcmc.id,
            status="historical",
            valid_from=date(1976, 7, 2),
            valid_to=date(2025, 6, 30),
            source_name="gso_vn_admin_historical",
        )
        db.add(q1_hist)
        db.flush()

    code_to_unit: dict[str, AdministrativeUnit] = {}
    boundaries_created = 0

    for spec in PILOT_4_WARDS_SPEC:
        unit = db.scalars(
            select(AdministrativeUnit).where(
                AdministrativeUnit.code == spec["code"],
                AdministrativeUnit.status == "active",
            )
        ).first()
        if unit is None:
            unit = AdministrativeUnit(
                id=f"unit-ward-{spec['code']}",
                code=spec["code"],
                name=spec["name"],
                normalized_name=normalize_vn_name(spec["name"]),
                level="ward",
                parent_id=hcmc.id,  # Post-merger ward directly under province (no district level required)
                status="active",
                valid_from=date(2025, 7, 1),
                source_name="hcmc_2025_ward_arrangement",
                metadata_json={"non_buildable_boxes": spec["non_buildable_boxes"]},
            )
            db.add(unit)
            db.flush()
        code_to_unit[spec["code"]] = unit

        existing_b = db.scalars(
            select(AdministrativeBoundary).where(
                AdministrativeBoundary.admin_unit_id == unit.id,
                AdministrativeBoundary.boundary_version == boundary_version,
            )
        ).first()
        if existing_b is None:
            val = validate_polygon_geojson(spec["geojson"])
            min_lat, min_lon, max_lat, max_lon = val.bbox
            db.add(
                AdministrativeBoundary(
                    id=str(uuid4()),
                    admin_unit_id=unit.id,
                    boundary_version=boundary_version,
                    geom=_boundary_geom_value(db, val.wkt),
                    geojson=spec["geojson"],
                    bbox_min_lat=min_lat,
                    bbox_min_lon=min_lon,
                    bbox_max_lat=max_lat,
                    bbox_max_lon=max_lon,
                    crs="EPSG:4326",
                    source_name="osm_odbl_hcmc_pilot_4wards",
                    license="ODbL-1.0",
                    validation_status="valid",
                    validation_errors=[],
                    valid_from=date(2025, 7, 1),
                    is_active=True,
                )
            )
            boundaries_created += 1

    mappings_created = 0
    for old_code, old_name, targets in HISTORICAL_PRE_MERGER_WARDS:
        old_u = db.scalars(select(AdministrativeUnit).where(AdministrativeUnit.code == old_code)).first()
        if old_u is None:
            old_u = AdministrativeUnit(
                id=f"unit-hist-{old_code}",
                code=old_code,
                name=old_name,
                normalized_name=normalize_vn_name(old_name),
                level="ward",
                parent_id=q1_hist.id,
                status="merged",
                valid_from=date(1976, 7, 2),
                valid_to=date(2025, 6, 30),
                source_name="gso_vn_admin_historical",
            )
            db.add(old_u)
            db.flush()

        for new_code, rel_type, ratio in targets:
            new_u = code_to_unit[new_code]
            exists_map = db.scalars(
                select(AdministrativeUnitMapping).where(
                    AdministrativeUnitMapping.old_unit_id == old_u.id,
                    AdministrativeUnitMapping.new_unit_id == new_u.id,
                    AdministrativeUnitMapping.mapping_version == DEFAULT_MERGER_MAPPING_VERSION,
                )
            ).first()
            if exists_map is None:
                db.add(
                    AdministrativeUnitMapping(
                        id=str(uuid4()),
                        old_unit_id=old_u.id,
                        new_unit_id=new_u.id,
                        mapping_version=DEFAULT_MERGER_MAPPING_VERSION,
                        relation_type=rel_type,
                        overlap_ratio=ratio,
                        effective_date=date(2025, 7, 1),
                        notes=f"{old_name} -> {new_u.name}",
                    )
                )
                mappings_created += 1

    db.commit()

    lookup_summary = None
    if rebuild_lookup:
        existing_lookup_cnt = db.scalars(
            select(AdminH3Lookup.id).where(AdminH3Lookup.boundary_version == boundary_version).limit(1)
        ).first()
        if existing_lookup_cnt is None or boundaries_created > 0:
            lookup_summary = rebuild_admin_h3_lookup(db, boundary_version=boundary_version)

    return {
        "boundary_version": boundary_version,
        "active_wards": len(code_to_unit),
        "boundaries_created": boundaries_created,
        "mappings_created": mappings_created,
        "lookup": lookup_summary,
    }


def import_boundary_version(
    db: Session,
    req: BoundaryImportRequest,
    *,
    actor_id: str | None = None,
) -> dict:
    """M1-34 & M1-49: Validate & store versioned boundary polygons; quarantine invalid geometries."""
    code_to_unit: dict[str, AdministrativeUnit] = {
        u.code: u for u in db.scalars(select(AdministrativeUnit)).all()
    }
    valid_records: list[tuple[AdministrativeUnit, AdministrativeBoundary, list]] = []
    quarantined: list[dict] = []
    overlap_warnings: list[str] = []

    for item in req.units:
        parent_id = None
        if item.parent_code and item.parent_code in code_to_unit:
            parent_id = code_to_unit[item.parent_code].id

        unit = code_to_unit.get(item.code)
        if unit is None:
            unit = AdministrativeUnit(
                id=str(uuid4()),
                code=str(item.code),  # Preserves leading zeros
                name=item.name,
                normalized_name=normalize_vn_name(item.name),
                level=item.level,
                parent_id=parent_id,
                status=item.status,
                valid_from=item.valid_from,
                valid_to=item.valid_to,
                source_name=req.source_name,
            )
            db.add(unit)
            db.flush()
            code_to_unit[unit.code] = unit

        val = validate_polygon_geojson(item.geojson)
        min_lat, min_lon, max_lat, max_lon = val.bbox
        b_status = "valid" if val.is_valid else "quarantined_invalid"
        b_active = bool(req.activate and val.is_valid)

        existing = db.scalars(
            select(AdministrativeBoundary).where(
                AdministrativeBoundary.admin_unit_id == unit.id,
                AdministrativeBoundary.boundary_version == req.boundary_version,
            )
        ).first()
        geom_val = _boundary_geom_value(db, val.wkt if val.is_valid else "MULTIPOLYGON EMPTY")
        if existing is None:
            boundary = AdministrativeBoundary(
                id=str(uuid4()),
                admin_unit_id=unit.id,
                boundary_version=req.boundary_version,
                geom=geom_val,
                geojson=item.geojson,
                bbox_min_lat=min_lat,
                bbox_min_lon=min_lon,
                bbox_max_lat=max_lat,
                bbox_max_lon=max_lon,
                crs="EPSG:4326",
                source_name=req.source_name,
                license=req.license,
                validation_status=b_status,
                validation_errors=val.errors,
                valid_from=item.valid_from,
                valid_to=item.valid_to,
                is_active=b_active,
                published_by=actor_id,
            )
            db.add(boundary)
        else:
            existing.geom = geom_val
            existing.geojson = item.geojson
            existing.bbox_min_lat = min_lat
            existing.bbox_min_lon = min_lon
            existing.bbox_max_lat = max_lat
            existing.bbox_max_lon = max_lon
            existing.validation_status = b_status
            existing.validation_errors = val.errors
            existing.is_active = b_active
            boundary = existing

        if val.is_valid:
            valid_records.append((unit, boundary, val.multipolygon))
        else:
            quarantined.append({"code": unit.code, "name": unit.name, "errors": val.errors})

    # Pairwise interior overlap check among valid polygons of the same level
    for i in range(len(valid_records)):
        u_a, b_a, mp_a = valid_records[i]
        for j in range(i + 1, len(valid_records)):
            u_b, b_b, mp_b = valid_records[j]
            if u_a.level != u_b.level:
                continue
            if polygons_overlap(mp_a, mp_b):
                warn = f"interior_overlap_with:{u_b.code}"
                b_a.validation_status = "overlap_warning"
                b_a.validation_errors = list(set((b_a.validation_errors or []) + [warn]))
                b_b.validation_status = "overlap_warning"
                b_b.validation_errors = list(set((b_b.validation_errors or []) + [f"interior_overlap_with:{u_a.code}"]))
                overlap_warnings.append(f"{u_a.code}<->{u_b.code}")

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="m1.boundary.imported",
            target_type="boundary_version",
            target_id=req.boundary_version[:36],
            details={
                "boundary_version": req.boundary_version,
                "valid_count": len(valid_records),
                "quarantined_count": len(quarantined),
                "overlap_warnings": overlap_warnings,
            },
        )
    )
    db.commit()
    return {
        "boundary_version": req.boundary_version,
        "valid_count": len(valid_records),
        "quarantined": quarantined,
        "overlap_warnings": overlap_warnings,
    }


def _load_version_boundaries(
    db: Session,
    boundary_version: str,
) -> list[tuple[AdministrativeUnit, AdministrativeBoundary, list]]:
    rows = db.execute(
        select(AdministrativeUnit, AdministrativeBoundary)
        .join(AdministrativeBoundary, AdministrativeBoundary.admin_unit_id == AdministrativeUnit.id)
        .where(
            AdministrativeBoundary.boundary_version == boundary_version,
            AdministrativeBoundary.validation_status != "quarantined_invalid",
        )
        .order_by(AdministrativeUnit.code.asc())
    ).all()
    parsed: list[tuple[AdministrativeUnit, AdministrativeBoundary, list]] = []
    for unit, boundary in rows:
        try:
            mp = extract_multipolygon(boundary.geojson)
            parsed.append((unit, boundary, mp))
        except ValueError:
            continue
    return parsed


def assign_point_to_admin_unit(
    db: Session,
    latitude: float,
    longitude: float,
    *,
    boundary_version: str | None = None,
    preloaded_boundaries: list[tuple[AdministrativeUnit, AdministrativeBoundary, list]] | None = None,
) -> SpatialUnitAssignment:
    """M1-10 & M1-36: Assign `admin_unit_id` strictly from polygon geometry (`Covers`), never from H3 cell."""
    lat, lon = validate_lat_lon(latitude, longitude)
    b_ver = boundary_version or active_boundary_version(db)
    if not b_ver:
        return SpatialUnitAssignment(None, None, None, None, False, [], "no_active_boundary_version")

    candidates = preloaded_boundaries if preloaded_boundaries is not None else _load_version_boundaries(db, b_ver)
    inside_matches: list[AdministrativeUnit] = []
    edge_matches: list[AdministrativeUnit] = []

    for unit, boundary, mp in candidates:
        if not (boundary.bbox_min_lat - 0.0002 <= lat <= boundary.bbox_max_lat + 0.0002):
            continue
        if not (boundary.bbox_min_lon - 0.0002 <= lon <= boundary.bbox_max_lon + 0.0002):
            continue
        rel = point_in_multipolygon_detail(lat, lon, mp)
        if rel == "inside":
            inside_matches.append(unit)
        elif rel == "on_boundary":
            edge_matches.append(unit)

    if len(inside_matches) == 1 and not edge_matches:
        u = inside_matches[0]
        return SpatialUnitAssignment(u.id, u.code, u.name, b_ver, False, [u.code], "unique_interior_cover")

    all_matches = inside_matches + [u for u in edge_matches if u not in inside_matches]
    if not all_matches:
        return SpatialUnitAssignment(None, None, None, b_ver, False, [], "outside_all_boundaries")

    if len(all_matches) == 1:
        u = all_matches[0]
        return SpatialUnitAssignment(u.id, u.code, u.name, b_ver, False, [u.code], "unique_boundary_cover")

    # Point lies on a shared ward border or inside overlapping polygons -> flag boundary_ambiguous=True!
    all_matches.sort(key=lambda item: item.code)
    chosen = all_matches[0]
    return SpatialUnitAssignment(
        chosen.id,
        chosen.code,
        chosen.name,
        b_ver,
        True,
        [u.code for u in all_matches],
        "ambiguous_shared_border_or_overlap",
    )


def _cell_exclusion_reason(cell_id: str, unit: AdministrativeUnit) -> str | None:
    boxes = (unit.metadata_json or {}).get("non_buildable_boxes") or []
    if not boxes:
        return None
    c_lat, c_lon = cell_to_lat_lon(cell_id)
    for min_lat, min_lon, max_lat, max_lon, reason in boxes:
        if min_lat <= c_lat <= max_lat and min_lon <= c_lon <= max_lon:
            return str(reason)
    return None


def rebuild_admin_h3_lookup(
    db: Session,
    *,
    boundary_version: str | None = None,
    resolutions: tuple[int, ...] = (8, 9, 10),
    actor_id: str | None = None,
) -> dict:
    """M1-38..40: Transactional, idempotent rebuild of `admin_h3_lookup` and POI spatial tags."""
    b_ver = boundary_version or active_boundary_version(db)
    if not b_ver:
        ensure_pilot_boundaries_seeded(db, rebuild_lookup=False)
        b_ver = DEFAULT_PILOT_BOUNDARY_VERSION

    boundaries = _load_version_boundaries(db, b_ver)
    db.execute(
        delete(AdminH3Lookup).where(
            AdminH3Lookup.boundary_version == b_ver,
            AdminH3Lookup.resolution.in_(list(resolutions)),
        )
    )

    inserted_core = 0
    inserted_border = 0
    cell_unit_counts: dict[str, int] = {}

    for unit, boundary, mp in boundaries:
        for res in resolutions:
            candidate_cells = cells_covering_bbox(
                boundary.bbox_min_lat,
                boundary.bbox_min_lon,
                boundary.bbox_max_lat,
                boundary.bbox_max_lon,
                res,
            )
            for cell in candidate_cells:
                rel, ratio = classify_cell_against_multipolygon(cell, mp)
                if rel == "outside" or ratio <= 0.0:
                    continue
                excl = _cell_exclusion_reason(cell, unit) if res == 9 else None
                db.add(
                    AdminH3Lookup(
                        id=str(uuid4()),
                        h3_cell=cell,
                        resolution=res,
                        admin_unit_id=unit.id,
                        boundary_version=b_ver,
                        relation_type=rel,
                        overlap_ratio=ratio,
                        eligible_for_coverage=(excl is None),
                        exclusion_reason=excl,
                    )
                )
                if rel == "core":
                    inserted_core += 1
                else:
                    inserted_border += 1
                if res == 9:
                    cell_unit_counts[cell] = cell_unit_counts.get(cell, 0) + 1

    # Update all POIs atomically to the rebuilt boundary_version
    pois = db.scalars(select(POI)).all()
    pois_assigned = 0
    pois_ambiguous = 0
    pois_outside = 0

    for poi in pois:
        try:
            r9 = lat_lon_to_cell(poi.latitude, poi.longitude, 9)
            r8 = cell_to_parent(r9, 8)
        except ValueError:
            continue
        poi.h3_r9 = r9
        poi.h3_r8 = r8
        assign = assign_point_to_admin_unit(
            db,
            poi.latitude,
            poi.longitude,
            boundary_version=b_ver,
            preloaded_boundaries=boundaries,
        )
        poi.admin_unit_id = assign.admin_unit_id
        poi.ward_code = assign.ward_code
        poi.boundary_version = b_ver
        poi.boundary_ambiguous = assign.boundary_ambiguous
        if assign.admin_unit_id:
            pois_assigned += 1
            if assign.boundary_ambiguous:
                pois_ambiguous += 1
        else:
            pois_outside += 1

    idem_key = f"boundary-rebuild:{b_ver}:{','.join(str(r) for r in sorted(resolutions))}:{uuid4().hex[:8]}"
    db.add(
        CatalogOutboxEvent(
            id=str(uuid4()),
            event_type="BoundaryVersionUpdated",
            aggregate_type="boundary_version",
            aggregate_id=b_ver,
            catalog_version="v1",
            boundary_version=b_ver,
            payload={
                "resolutions": list(resolutions),
                "core_cells": inserted_core,
                "border_cells": inserted_border,
                "pois_assigned": pois_assigned,
            },
            idempotency_key=idem_key,
            status="pending",
        )
    )
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="m1.h3_lookup.rebuilt",
            target_type="boundary_version",
            target_id=b_ver[:36],
            details={
                "boundary_version": b_ver,
                "resolutions": list(resolutions),
                "core_cells": inserted_core,
                "border_cells": inserted_border,
                "multi_unit_r9_cells": sum(1 for cnt in cell_unit_counts.values() if cnt > 1),
                "pois_assigned": pois_assigned,
                "pois_ambiguous": pois_ambiguous,
                "pois_outside": pois_outside,
            },
        )
    )
    db.commit()

    return {
        "boundary_version": b_ver,
        "resolutions": list(resolutions),
        "core_cells": inserted_core,
        "border_cells": inserted_border,
        "multi_unit_r9_cells": sum(1 for cnt in cell_unit_counts.values() if cnt > 1),
        "pois_assigned": pois_assigned,
        "pois_ambiguous": pois_ambiguous,
        "pois_outside": pois_outside,
    }


def remap_historical_pois(
    db: Session,
    req: HistoricalRemapRequest,
    *,
    actor_id: str | None = None,
) -> dict:
    """M1-35: Batch reassign POIs across historical ward mergers/splits without changing POI IDs."""
    code_to_unit = {u.code: u for u in db.scalars(select(AdministrativeUnit)).all()}
    created_mappings = 0

    for item in req.mappings:
        old_u = code_to_unit.get(item.old_code)
        new_u = code_to_unit.get(item.new_code)
        if old_u is None or new_u is None:
            continue
        existing = db.scalars(
            select(AdministrativeUnitMapping).where(
                AdministrativeUnitMapping.old_unit_id == old_u.id,
                AdministrativeUnitMapping.new_unit_id == new_u.id,
                AdministrativeUnitMapping.mapping_version == req.mapping_version,
            )
        ).first()
        if existing is None:
            db.add(
                AdministrativeUnitMapping(
                    id=str(uuid4()),
                    old_unit_id=old_u.id,
                    new_unit_id=new_u.id,
                    mapping_version=req.mapping_version,
                    relation_type=item.relation_type,
                    overlap_ratio=item.overlap_ratio,
                    notes=item.notes,
                )
            )
            created_mappings += 1

    db.flush()
    boundaries = _load_version_boundaries(db, req.target_boundary_version)
    mappings_by_old: dict[str, list[AdministrativeUnitMapping]] = {}
    for m in db.scalars(
        select(AdministrativeUnitMapping).where(AdministrativeUnitMapping.mapping_version == req.mapping_version)
    ).all():
        mappings_by_old.setdefault(m.old_unit_id, []).append(m)

    id_to_unit = {u.id: u for u in code_to_unit.values()}
    remapped = 0
    for poi in db.scalars(select(POI)).all():
        prev_unit_id = poi.admin_unit_id
        prev_ward_code = poi.ward_code
        prev_version = poi.boundary_version

        # Spatial assignment on target boundary version takes precedence (especially for split wards!)
        assign = assign_point_to_admin_unit(
            db,
            poi.latitude,
            poi.longitude,
            boundary_version=req.target_boundary_version,
            preloaded_boundaries=boundaries,
        )
        if assign.admin_unit_id:
            new_unit_id = assign.admin_unit_id
            new_ward_code = assign.ward_code
            ambig = assign.boundary_ambiguous
        elif prev_unit_id in mappings_by_old and len(mappings_by_old[prev_unit_id]) == 1:
            # Deterministic 1-to-1 merger fallback when target polygon is not yet loaded
            target_m = mappings_by_old[prev_unit_id][0]
            target_u = id_to_unit.get(target_m.new_unit_id)
            new_unit_id = target_m.new_unit_id
            new_ward_code = target_u.code if target_u else None
            ambig = False
        else:
            continue

        details = dict(poi.details or {})
        history = list(details.get("admin_unit_history") or [])
        if prev_ward_code and prev_ward_code != new_ward_code:
            history.append(
                {
                    "admin_unit_id": prev_unit_id,
                    "ward_code": prev_ward_code,
                    "boundary_version": prev_version,
                    "mapping_version": req.mapping_version,
                }
            )
            details["admin_unit_history"] = history[-10:]
            poi.details = details

        poi.admin_unit_id = new_unit_id
        poi.ward_code = new_ward_code
        poi.boundary_version = req.target_boundary_version
        poi.boundary_ambiguous = ambig
        remapped += 1

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="m1.boundary.historical_remap",
            target_type="mapping_version",
            target_id=req.mapping_version[:36],
            details={
                "mapping_version": req.mapping_version,
                "target_boundary_version": req.target_boundary_version,
                "created_mappings": created_mappings,
                "remapped_pois": remapped,
            },
        )
    )
    db.commit()
    return {
        "mapping_version": req.mapping_version,
        "target_boundary_version": req.target_boundary_version,
        "created_mappings": created_mappings,
        "remapped_pois": remapped,
    }
