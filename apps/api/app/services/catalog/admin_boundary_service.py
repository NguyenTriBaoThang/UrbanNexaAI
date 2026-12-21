"""Administrative unit catalog, versioned boundary ingestion, validation queue, and merge history (M1-33..M1-35)."""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from geoalchemy2.elements import WKTElement
from shapely import unary_union
from shapely.geometry import MultiPolygon, Point, Polygon, mapping, shape
from shapely.validation import explain_validity
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.admin_geo_entities import (
    AdministrativeUnitHistory,
    BoundaryManifest,
    BoundaryValidationIssue,
    M1AdministrativeBoundary,
    M1AdministrativeUnit,
    POIAdminSnapshot,
)
from app.models.entities import AuditLog, POI
from app.schemas.catalog_admin import (
    AdminUnitImportPayload,
    BoundaryDatasetImportPayload,
    BoundaryIssueResolvePayload,
    UnitTransitionBatchPayload,
)

SUPPORTED_CRS = {"EPSG:4326", "CRS84", "OGC:CRS84", "4326"}
OVERLAP_AREA_EPSILON = 1e-10
GAP_AREA_EPSILON = 1e-10


def _fail(code: str, message: str, status_code: int = 422, **details) -> None:
    raise HTTPException(status_code=status_code, detail={"code": code, "message": message, **details})


def normalize_admin_name(value: str) -> str:
    """Fold Vietnamese diacritics and punctuation for normalized lookup."""
    decomposed = unicodedata.normalize("NFKD", value.strip().casefold().replace("đ", "d"))
    unaccented = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", unaccented).split())


def _approx_area_sqkm(geom) -> float:
    """Estimate planar-projected geodesic area in km^2 around the geometry's centroid latitude."""
    if geom.is_empty:
        return 0.0
    centroid_lat = geom.centroid.y
    km_per_deg_lat = 111.13292
    km_per_deg_lon = 111.41284 * max(0.01, math.cos(math.radians(centroid_lat)))
    return round(abs(geom.area) * km_per_deg_lat * km_per_deg_lon, 6)


def _digest(payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _audit(db: Session, actor_id: str | None, action: str, target_type: str, target_id: str, details: dict) -> None:
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
            created_at=datetime.now(timezone.utc),
        )
    )


def _validate_coordinates_in_geojson(geom_dict: dict) -> tuple[bool, str | None]:
    geom_type = geom_dict.get("type")
    if geom_type not in {"Polygon", "MultiPolygon"}:
        return False, f"Unsupported geometry type {geom_type!r}; expected Polygon or MultiPolygon."
    coords = geom_dict.get("coordinates")
    if not isinstance(coords, list) or not coords:
        return False, "Geometry coordinates are empty."

    def _walk(node):
        if isinstance(node, (list, tuple)) and node and isinstance(node[0], (int, float)):
            if len(node) < 2:
                raise ValueError("Coordinate tuple must have [lon, lat].")
            lon, lat = float(node[0]), float(node[1])
            if not (math.isfinite(lon) and math.isfinite(lat)):
                raise ValueError("Coordinate contains non-finite number.")
            if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
                raise ValueError(f"Coordinate ({lon}, {lat}) outside WGS84 bounds.")
            return
        if isinstance(node, (list, tuple)):
            for item in node:
                _walk(item)

    try:
        _walk(coords)
    except (TypeError, ValueError) as exc:
        return False, str(exc)
    return True, None


def _as_multipolygon(geom) -> MultiPolygon:
    if isinstance(geom, Polygon):
        return MultiPolygon([geom])
    if isinstance(geom, MultiPolygon):
        return geom
    raise ValueError(f"Expected Polygon/MultiPolygon, got {geom.geom_type}")


def import_administrative_units(
    db: Session, payload: AdminUnitImportPayload, actor_id: str | None = None
) -> dict[str, object]:
    """Import or upsert versioned administrative units (M1-33).

    - Preserves string codes with leading zeros (e.g. '001', '07901').
    - Supports current 2-tier (province -> ward) without requiring a district row.
    - Enforces that `district`-level units are marked historical (`is_historical=True`).
    """
    seen_codes: set[tuple[str, str]] = set()
    ordered_items = []
    for item in payload.units:
        unit_version = item.version or payload.version
        key = (item.code, unit_version)
        if key in seen_codes:
            _fail("DUPLICATE_UNIT_CODE", f"Duplicate unit code {item.code!r} in version {unit_version!r}.")
        seen_codes.add(key)

        if item.level == "province" and item.parent_code is not None:
            _fail("PROVINCE_CANNOT_HAVE_PARENT", f"Province {item.code!r} cannot declare parent_code.")
        if item.level == "district" and not item.is_historical:
            _fail(
                "DISTRICT_IS_HISTORICAL_ONLY",
                f"District unit {item.code!r} must set is_historical=True; current catalog uses 2-tier province->ward.",
            )
        if item.parent_code == item.code:
            _fail("SELF_PARENT_FORBIDDEN", f"Unit {item.code!r} cannot be its own parent.")
        ordered_items.append((item, unit_version))

    # Load existing units for targeted versions so re-imports are idempotent.
    versions = {ver for _, ver in ordered_items}
    existing_by_key: dict[tuple[str, str], M1AdministrativeUnit] = {
        (row.code, row.version): row
        for row in db.scalars(select(M1AdministrativeUnit).where(M1AdministrativeUnit.version.in_(versions))).all()
    }

    level_rank = {"province": 0, "district": 1, "ward": 2}
    ordered_items.sort(key=lambda pair: level_rank[pair[0].level])

    created_count = 0
    updated_count = 0
    for item, unit_version in ordered_items:
        parent_id: str | None = None
        if item.parent_code is not None:
            parent = existing_by_key.get((item.parent_code, unit_version))
            if parent is None:
                _fail(
                    "PARENT_UNIT_NOT_FOUND",
                    f"Parent code {item.parent_code!r} not found in version {unit_version!r} for unit {item.code!r}.",
                )
            if item.level == "ward" and parent.level == "district" and not item.is_historical:
                _fail(
                    "ACTIVE_WARD_CANNOT_REQUIRE_DISTRICT",
                    f"Active ward {item.code!r} must link to province (or mark historical when linking to district).",
                )
            if level_rank[parent.level] >= level_rank[item.level]:
                _fail(
                    "INVALID_HIERARCHY_PARENT",
                    f"Unit {item.code!r} ({item.level}) cannot have parent {parent.code!r} ({parent.level}).",
                )
            parent_id = parent.id

        status = item.status or ("historical" if item.is_historical else "active")
        if item.is_historical and status == "active":
            status = "historical"

        row = existing_by_key.get((item.code, unit_version))
        if row is None:
            row = M1AdministrativeUnit(
                id=str(uuid4()),
                code=item.code,
                name=item.name.strip(),
                normalized_name=normalize_admin_name(item.name),
                level=item.level,
                parent_id=parent_id,
                version=unit_version,
                is_historical=item.is_historical,
                status=status,
                valid_from=item.valid_from,
                valid_to=item.valid_to,
                source_name=(item.source_name or payload.source_name).strip(),
                source_uri=item.source_uri or payload.source_uri,
                metadata_json=item.metadata_json,
            )
            db.add(row)
            existing_by_key[(item.code, unit_version)] = row
            created_count += 1
        else:
            row.name = item.name.strip()
            row.normalized_name = normalize_admin_name(item.name)
            row.level = item.level
            row.parent_id = parent_id
            row.is_historical = item.is_historical
            row.status = status
            row.valid_from = item.valid_from
            row.valid_to = item.valid_to
            row.source_name = (item.source_name or payload.source_name).strip()
            row.source_uri = item.source_uri or payload.source_uri
            row.metadata_json = item.metadata_json
            updated_count += 1

    db.flush()
    _audit(
        db,
        actor_id,
        "admin_units.imported",
        "administrative_unit",
        payload.version,
        {"version": payload.version, "created": created_count, "updated": updated_count},
    )
    return {
        "version": payload.version,
        "created_count": created_count,
        "updated_count": updated_count,
        "total_processed": created_count + updated_count,
    }


def import_boundary_dataset(
    db: Session, payload: BoundaryDatasetImportPayload, actor_id: str | None = None
) -> dict[str, object]:
    """Ingest versioned polygon boundaries with manifest & validation queue (M1-34).

    Invalid geometries, overlaps, and topological gaps are NEVER silently repaired;
    they are persisted into `boundary_validation_issues` with `status='open'`.
    """
    units_by_code = {
        row.code: row
        for row in db.scalars(select(M1AdministrativeUnit).where(M1AdministrativeUnit.version == payload.version)).all()
    }
    if not units_by_code:
        _fail("VERSION_UNITS_NOT_FOUND", f"No administrative units registered for version {payload.version!r}.", 404)

    feature_codes = [f.unit_code for f in payload.features]
    if len(feature_codes) != len(set(feature_codes)):
        _fail("DUPLICATE_BOUNDARY_UNIT", "Each unit_code may appear at most once per boundary dataset import.")

    checksum = _digest(
        {
            "version": payload.version,
            "crs": payload.crs,
            "features": sorted(
                [(f.unit_code, f.geometry) for f in payload.features],
                key=lambda pair: pair[0],
            ),
        }
    )

    manifest = db.scalar(select(BoundaryManifest).where(BoundaryManifest.version == payload.version))
    now = datetime.now(timezone.utc)
    if manifest is None:
        manifest = BoundaryManifest(
            id=str(uuid4()),
            version=payload.version,
            source_name=payload.source_name.strip(),
            source_uri=payload.source_uri,
            license=payload.license,
            crs=payload.crs.strip(),
            checksum_sha256=checksum,
            status="draft",
            valid_from=payload.valid_from,
            valid_to=payload.valid_to,
            summary={},
        )
        db.add(manifest)
        db.flush()
    else:
        manifest.source_name = payload.source_name.strip()
        manifest.source_uri = payload.source_uri
        manifest.license = payload.license
        manifest.crs = payload.crs.strip()
        manifest.checksum_sha256 = checksum
        manifest.valid_from = payload.valid_from
        manifest.valid_to = payload.valid_to

    # Clear open auto-generated issues for this version before re-validating fresh dataset.
    for old_issue in db.scalars(
        select(BoundaryValidationIssue).where(
            BoundaryValidationIssue.version == payload.version,
            BoundaryValidationIssue.status == "open",
        )
    ).all():
        db.delete(old_issue)
    db.flush()

    crs_norm = payload.crs.strip().upper()
    crs_valid = crs_norm in SUPPORTED_CRS

    existing_boundaries = {
        row.unit_id: row
        for row in db.scalars(
            select(M1AdministrativeBoundary).where(M1AdministrativeBoundary.version == payload.version)
        ).all()
    }

    valid_geoms_by_level: dict[str, list[tuple[M1AdministrativeUnit, M1AdministrativeBoundary, MultiPolygon]]] = defaultdict(list)
    valid_count = 0
    invalid_count = 0
    issue_rows: list[BoundaryValidationIssue] = []

    for feat in payload.features:
        unit = units_by_code.get(feat.unit_code)
        if unit is None:
            _fail(
                "BOUNDARY_UNIT_NOT_FOUND",
                f"Unit code {feat.unit_code!r} does not exist in version {payload.version!r}.",
                404,
            )

        boundary = existing_boundaries.get(unit.id)
        if boundary is None:
            boundary = M1AdministrativeBoundary(
                id=str(uuid4()),
                unit_id=unit.id,
                manifest_id=manifest.id,
                version=payload.version,
            )
            db.add(boundary)
            existing_boundaries[unit.id] = boundary

        boundary.manifest_id = manifest.id
        boundary.crs = payload.crs.strip()
        boundary.srid = 4326
        boundary.raw_geojson = feat.geometry
        boundary.source_name = (feat.source_name or payload.source_name).strip()
        boundary.source_uri = feat.source_uri or payload.source_uri
        boundary.valid_from = feat.valid_from or payload.valid_from
        boundary.valid_to = feat.valid_to or payload.valid_to

        def _record_invalid(issue_type: str, description: str, details: dict | None = None):
            nonlocal invalid_count
            invalid_count += 1
            boundary.geom = None
            boundary.bbox = []
            boundary.area_sqkm = None
            boundary.is_valid_geom = False
            boundary.validation_status = "invalid"
            db.flush()
            issue = BoundaryValidationIssue(
                id=str(uuid4()),
                version=payload.version,
                manifest_id=manifest.id,
                boundary_id=boundary.id,
                unit_id=unit.id,
                issue_type=issue_type,
                severity="error",
                description=description,
                details=details or {},
                status="open",
            )
            db.add(issue)
            issue_rows.append(issue)

        if not crs_valid:
            _record_invalid(
                "crs_mismatch",
                f"Unsupported CRS {payload.crs!r} for unit {unit.code}; expected EPSG:4326.",
                {"crs": payload.crs, "unit_code": unit.code},
            )
            continue

        coords_ok, coord_err = _validate_coordinates_in_geojson(feat.geometry)
        if not coords_ok:
            _record_invalid(
                "empty_geometry" if "empty" in (coord_err or "").lower() else "invalid_geometry",
                coord_err or "Invalid GeoJSON geometry.",
                {"unit_code": unit.code},
            )
            continue

        try:
            parsed = shape(feat.geometry)
            multipoly = _as_multipolygon(parsed)
        except Exception as exc:
            _record_invalid(
                "invalid_geometry",
                f"Cannot parse polygon geometry for {unit.code}: {exc}",
                {"unit_code": unit.code},
            )
            continue

        if multipoly.is_empty:
            _record_invalid("empty_geometry", f"Empty polygon for unit {unit.code}.", {"unit_code": unit.code})
            continue

        if not multipoly.is_valid:
            reason = explain_validity(multipoly)
            issue_type = "self_intersection" if "self-intersection" in reason.lower() else "invalid_geometry"
            _record_invalid(
                issue_type,
                f"Geometry validation failed for {unit.code}: {reason}",
                {"unit_code": unit.code, "reason": reason},
            )
            continue

        minx, miny, maxx, maxy = multipoly.bounds
        boundary.geom = WKTElement(multipoly.wkt, srid=4326)
        boundary.bbox = [round(minx, 7), round(miny, 7), round(maxx, 7), round(maxy, 7)]
        boundary.area_sqkm = _approx_area_sqkm(multipoly)
        boundary.is_valid_geom = True
        boundary.validation_status = "valid"
        valid_geoms_by_level[unit.level].append((unit, boundary, multipoly))
        valid_count += 1

    db.flush()

    overlap_count = 0
    gap_count = 0
    for level, entries in valid_geoms_by_level.items():
        if payload.check_overlaps and len(entries) >= 2:
            for idx, (unit_a, bnd_a, poly_a) in enumerate(entries):
                for unit_b, bnd_b, poly_b in entries[idx + 1 :]:
                    if (
                        poly_a.bounds[2] < poly_b.bounds[0]
                        or poly_b.bounds[2] < poly_a.bounds[0]
                        or poly_a.bounds[3] < poly_b.bounds[1]
                        or poly_b.bounds[3] < poly_a.bounds[1]
                    ):
                        continue
                    if not poly_a.intersects(poly_b):
                        continue
                    inter = poly_a.intersection(poly_b)
                    if inter.area > OVERLAP_AREA_EPSILON:
                        overlap_count += 1
                        issue = BoundaryValidationIssue(
                            id=str(uuid4()),
                            version=payload.version,
                            manifest_id=manifest.id,
                            boundary_id=bnd_a.id,
                            unit_id=unit_a.id,
                            related_unit_id=unit_b.id,
                            issue_type="overlap",
                            severity="error",
                            description=(
                                f"Overlap detected at level {level} between {unit_a.code} ({unit_a.name}) "
                                f"and {unit_b.code} ({unit_b.name})."
                            ),
                            details={
                                "unit_a_code": unit_a.code,
                                "unit_b_code": unit_b.code,
                                "overlap_area_sqkm": _approx_area_sqkm(inter),
                                "intersection_geojson": mapping(inter),
                            },
                            status="open",
                        )
                        db.add(issue)
                        issue_rows.append(issue)

        if payload.check_gaps and len(entries) >= 2:
            input_holes_wkt = set()
            for _, _, mp in entries:
                for poly in mp.geoms:
                    for ring in poly.interiors:
                        input_holes_wkt.add(Polygon(ring).wkt)
            merged = unary_union([mp for _, _, mp in entries])
            merged_polys = list(merged.geoms) if isinstance(merged, MultiPolygon) else [merged]
            for merged_poly in merged_polys:
                if not isinstance(merged_poly, Polygon):
                    continue
                for ring in merged_poly.interiors:
                    hole_poly = Polygon(ring)
                    if hole_poly.area > GAP_AREA_EPSILON and hole_poly.wkt not in input_holes_wkt:
                        gap_count += 1
                        issue = BoundaryValidationIssue(
                            id=str(uuid4()),
                            version=payload.version,
                            manifest_id=manifest.id,
                            unit_id=entries[0][0].id,
                            issue_type="gap",
                            severity="warning",
                            description=f"Uncovered internal gap detected among {level} boundaries in version {payload.version}.",
                            details={
                                "level": level,
                                "gap_area_sqkm": _approx_area_sqkm(hole_poly),
                                "gap_geojson": mapping(hole_poly),
                            },
                            status="open",
                        )
                        db.add(issue)
                        issue_rows.append(issue)

    has_blocking_errors = invalid_count > 0 or overlap_count > 0
    if payload.publish and has_blocking_errors:
        _fail(
            "BOUNDARY_VALIDATION_FAILED",
            "Cannot publish boundary version while geometry errors or overlaps remain open.",
            409,
            invalid_count=invalid_count,
            overlap_count=overlap_count,
        )

    manifest.summary = {
        "total_features": len(payload.features),
        "valid_count": valid_count,
        "invalid_count": invalid_count,
        "overlap_count": overlap_count,
        "gap_count": gap_count,
    }
    if payload.publish:
        manifest.status = "published"
        manifest.published_by = actor_id
        manifest.published_at = now
    else:
        manifest.status = "draft" if has_blocking_errors else "validated"

    db.flush()
    _audit(
        db,
        actor_id,
        "boundary_dataset.imported",
        "boundary_manifest",
        manifest.id,
        {"version": payload.version, "status": manifest.status, **manifest.summary},
    )
    return {
        "manifest_id": manifest.id,
        "version": manifest.version,
        "checksum_sha256": manifest.checksum_sha256,
        "status": manifest.status,
        "summary": manifest.summary,
        "issues": [
            {
                "id": item.id,
                "issue_type": item.issue_type,
                "severity": item.severity,
                "description": item.description,
                "unit_id": item.unit_id,
                "related_unit_id": item.related_unit_id,
                "details": item.details,
                "status": item.status,
            }
            for item in issue_rows
        ],
    }


def resolve_boundary_issue(
    db: Session, issue_id: str, payload: BoundaryIssueResolvePayload, actor_id: str
) -> dict[str, object]:
    issue = db.get(BoundaryValidationIssue, issue_id)
    if issue is None:
        _fail("BOUNDARY_ISSUE_NOT_FOUND", "Boundary validation issue not found.", 404)
    issue.status = payload.status
    issue.resolved_by = actor_id
    issue.resolved_at = datetime.now(timezone.utc)
    issue.resolution_note = payload.note.strip()
    _audit(
        db,
        actor_id,
        f"boundary_issue.{payload.status}",
        "boundary_validation_issue",
        issue.id,
        {"version": issue.version, "issue_type": issue.issue_type, "note": issue.resolution_note},
    )
    db.flush()
    return {"id": issue.id, "status": issue.status, "resolved_at": issue.resolved_at, "resolution_note": issue.resolution_note}


def _format_unit_address(poi: POI, unit: M1AdministrativeUnit, parent: M1AdministrativeUnit | None) -> str:
    base = (poi.address or "").strip()
    suffix = f"{unit.name}, {parent.name}" if parent else unit.name
    return f"{base} ({suffix})" if base else suffix


def record_and_apply_transitions(
    db: Session, payload: UnitTransitionBatchPayload, actor_id: str | None = None
) -> dict[str, object]:
    """Record N-N unit merge/split transitions and migrate POI version snapshots while preserving POI IDs (M1-35)."""
    old_units = {
        row.code: row
        for row in db.scalars(select(M1AdministrativeUnit).where(M1AdministrativeUnit.version == payload.old_version)).all()
    }
    new_units = {
        row.code: row
        for row in db.scalars(select(M1AdministrativeUnit).where(M1AdministrativeUnit.version == payload.new_version)).all()
    }
    if not old_units or not new_units:
        _fail(
            "TRANSITION_UNITS_MISSING",
            f"Both old_version ({payload.old_version}) and new_version ({payload.new_version}) must have units.",
            404,
        )

    existing_edges = {
        (row.old_unit_id, row.new_unit_id, row.old_version, row.new_version): row
        for row in db.scalars(
            select(AdministrativeUnitHistory).where(
                AdministrativeUnitHistory.old_version == payload.old_version,
                AdministrativeUnitHistory.new_version == payload.new_version,
            )
        ).all()
    }

    old_to_new: dict[str, list[M1AdministrativeUnit]] = defaultdict(list)
    recorded = 0
    for item in payload.transitions:
        old_u = old_units.get(item.old_unit_code)
        new_u = new_units.get(item.new_unit_code)
        if old_u is None or new_u is None:
            _fail(
                "TRANSITION_CODE_NOT_FOUND",
                f"Cannot map {item.old_unit_code!r} ({payload.old_version}) -> {item.new_unit_code!r} ({payload.new_version}).",
                404,
            )
        old_to_new[old_u.id].append(new_u)
        edge_key = (old_u.id, new_u.id, payload.old_version, payload.new_version)
        if edge_key not in existing_edges:
            edge = AdministrativeUnitHistory(
                id=str(uuid4()),
                old_unit_id=old_u.id,
                new_unit_id=new_u.id,
                transition_type=item.transition_type,
                old_version=payload.old_version,
                new_version=payload.new_version,
                effective_at=payload.effective_at,
                share_ratio=item.share_ratio,
                legal_ref=payload.legal_ref,
                notes=item.notes,
            )
            db.add(edge)
            existing_edges[edge_key] = edge
            recorded += 1

    db.flush()
    reassigned_pois = 0
    ambiguous_pois = 0

    if payload.apply_to_pois and old_to_new:
        parent_lookup = {
            row.id: row
            for row in db.scalars(
                select(M1AdministrativeUnit).where(M1AdministrativeUnit.version.in_([payload.old_version, payload.new_version]))
            ).all()
        }
        new_boundaries = {}
        for bnd in db.scalars(
            select(M1AdministrativeBoundary).where(
                M1AdministrativeBoundary.version == payload.new_version,
                M1AdministrativeBoundary.is_valid_geom.is_(True),
            )
        ).all():
            if bnd.raw_geojson:
                new_boundaries[bnd.unit_id] = shape(bnd.raw_geojson)

        old_unit_ids = list(old_to_new.keys())
        # Collect POIs either currently assigned to those old units or recorded in old_version snapshots.
        snap_poi_ids = set(
            db.scalars(
                select(POIAdminSnapshot.poi_id).where(
                    POIAdminSnapshot.boundary_version == payload.old_version,
                    POIAdminSnapshot.admin_unit_id.in_(old_unit_ids),
                )
            ).all()
        )
        direct_pois = db.scalars(select(POI).where(POI.m1_admin_unit_id.in_(old_unit_ids))).all()
        poi_by_id: dict[str, POI] = {p.id: p for p in direct_pois}
        missing_ids = snap_poi_ids - poi_by_id.keys()
        if missing_ids:
            for p in db.scalars(select(POI).where(POI.id.in_(missing_ids))).all():
                poi_by_id[p.id] = p

        for poi in poi_by_id.values():
            old_snap = db.scalar(
                select(POIAdminSnapshot).where(
                    POIAdminSnapshot.poi_id == poi.id,
                    POIAdminSnapshot.boundary_version == payload.old_version,
                )
            )
            old_unit_id = old_snap.admin_unit_id if old_snap else poi.m1_admin_unit_id
            old_unit = parent_lookup.get(old_unit_id or "")
            if old_unit is None:
                continue

            # Ensure historical snapshot exists before moving current pointer to new_version.
            if old_snap is None:
                old_parent = parent_lookup.get(old_unit.parent_id or "")
                old_snap = POIAdminSnapshot(
                    id=str(uuid4()),
                    poi_id=poi.id,
                    boundary_version=payload.old_version,
                    admin_unit_id=old_unit.id,
                    admin_unit_code=old_unit.code,
                    admin_unit_name=old_unit.name,
                    parent_unit_name=old_parent.name if old_parent else None,
                    address_snapshot=_format_unit_address(poi, old_unit, old_parent),
                    assignment_status="assigned",
                    is_current=False,
                )
                db.add(old_snap)
            else:
                old_snap.is_current = False

            targets = old_to_new.get(old_unit.id, [])
            chosen_target: M1AdministrativeUnit | None = None
            status_out = "assigned"

            if len(targets) == 1:
                chosen_target = targets[0]
            elif len(targets) > 1:
                # Split case: disambiguate using new_version polygons (`covers`), never guess blindly.
                pt = Point(poi.longitude, poi.latitude)
                matches = [
                    cand for cand in targets if cand.id in new_boundaries and new_boundaries[cand.id].covers(pt)
                ]
                if len(matches) == 1:
                    chosen_target = matches[0]
                else:
                    status_out = "ambiguous"

            new_snap = db.scalar(
                select(POIAdminSnapshot).where(
                    POIAdminSnapshot.poi_id == poi.id,
                    POIAdminSnapshot.boundary_version == payload.new_version,
                )
            )
            if chosen_target is not None:
                new_parent = parent_lookup.get(chosen_target.parent_id or "")
                addr = _format_unit_address(poi, chosen_target, new_parent)
                if new_snap is None:
                    new_snap = POIAdminSnapshot(
                        id=str(uuid4()),
                        poi_id=poi.id,
                        boundary_version=payload.new_version,
                    )
                    db.add(new_snap)
                new_snap.admin_unit_id = chosen_target.id
                new_snap.admin_unit_code = chosen_target.code
                new_snap.admin_unit_name = chosen_target.name
                new_snap.parent_unit_name = new_parent.name if new_parent else None
                new_snap.address_snapshot = addr
                new_snap.assignment_status = "assigned"
                new_snap.is_current = True

                poi.m1_admin_unit_id = chosen_target.id
                poi.m1_boundary_version = payload.new_version
                poi.admin_assignment_status = "assigned"
                poi.district = chosen_target.name
                reassigned_pois += 1
            else:
                if new_snap is None:
                    new_snap = POIAdminSnapshot(
                        id=str(uuid4()),
                        poi_id=poi.id,
                        boundary_version=payload.new_version,
                    )
                    db.add(new_snap)
                new_snap.admin_unit_id = None
                new_snap.admin_unit_code = None
                new_snap.admin_unit_name = None
                new_snap.parent_unit_name = None
                new_snap.address_snapshot = poi.address
                new_snap.assignment_status = status_out
                new_snap.is_current = True

                poi.m1_admin_unit_id = None
                poi.m1_boundary_version = payload.new_version
                poi.admin_assignment_status = status_out
                ambiguous_pois += 1

    db.flush()
    _audit(
        db,
        actor_id,
        "admin_units.transition_applied",
        "administrative_unit_history",
        f"{payload.old_version}->{payload.new_version}",
        {
            "edges_recorded": recorded,
            "reassigned_pois": reassigned_pois,
            "ambiguous_pois": ambiguous_pois,
        },
    )
    return {
        "old_version": payload.old_version,
        "new_version": payload.new_version,
        "edges_recorded": recorded,
        "reassigned_pois": reassigned_pois,
        "ambiguous_pois": ambiguous_pois,
    }


def trace_unit_lineage(db: Session, unit_id: str) -> dict[str, object]:
    unit = db.get(M1AdministrativeUnit, unit_id)
    if unit is None:
        _fail("ADMIN_UNIT_NOT_FOUND", "Administrative unit not found.", 404)
    incoming = db.scalars(select(AdministrativeUnitHistory).where(AdministrativeUnitHistory.new_unit_id == unit.id)).all()
    outgoing = db.scalars(select(AdministrativeUnitHistory).where(AdministrativeUnitHistory.old_unit_id == unit.id)).all()
    related_ids = {e.old_unit_id for e in incoming} | {e.new_unit_id for e in outgoing}
    units_map = {
        row.id: row
        for row in db.scalars(select(M1AdministrativeUnit).where(M1AdministrativeUnit.id.in_(related_ids))).all()
    } if related_ids else {}

    def _edge_view(edge: AdministrativeUnitHistory, peer_id: str) -> dict:
        peer = units_map.get(peer_id)
        return {
            "transition_type": edge.transition_type,
            "old_version": edge.old_version,
            "new_version": edge.new_version,
            "effective_at": edge.effective_at,
            "share_ratio": edge.share_ratio,
            "legal_ref": edge.legal_ref,
            "unit": (
                {"id": peer.id, "code": peer.code, "name": peer.name, "level": peer.level, "version": peer.version}
                if peer
                else None
            ),
        }

    return {
        "unit": {"id": unit.id, "code": unit.code, "name": unit.name, "level": unit.level, "version": unit.version},
        "merged_from": [_edge_view(e, e.old_unit_id) for e in incoming],
        "transformed_into": [_edge_view(e, e.new_unit_id) for e in outgoing],
    }


def get_poi_history_by_version(db: Session, poi_id: str, version: str | None = None) -> dict[str, object]:
    poi = db.get(POI, poi_id)
    if poi is None:
        _fail("POI_NOT_FOUND", "POI not found.", 404)
    query = select(POIAdminSnapshot).where(POIAdminSnapshot.poi_id == poi.id)
    if version:
        query = query.where(POIAdminSnapshot.boundary_version == version)
    snapshots = db.scalars(query.order_by(POIAdminSnapshot.created_at.asc())).all()
    return {
        "poi_id": poi.id,
        "name": poi.name,
        "current_admin_unit_id": poi.m1_admin_unit_id,
        "current_boundary_version": poi.m1_boundary_version,
        "current_assignment_status": poi.admin_assignment_status,
        "snapshots": [
            {
                "boundary_version": s.boundary_version,
                "admin_unit_id": s.admin_unit_id,
                "admin_unit_code": s.admin_unit_code,
                "admin_unit_name": s.admin_unit_name,
                "parent_unit_name": s.parent_unit_name,
                "address_snapshot": s.address_snapshot,
                "assignment_status": s.assignment_status,
                "is_current": s.is_current,
            }
            for s in snapshots
        ],
    }


def aggregate_report_by_version(db: Session, version: str) -> dict[str, object]:
    """Compute POI summary report pinned to a specific boundary_version (M1-35)."""
    units = db.scalars(
        select(M1AdministrativeUnit).where(M1AdministrativeUnit.version == version).order_by(M1AdministrativeUnit.code)
    ).all()
    if not units:
        _fail("VERSION_UNITS_NOT_FOUND", f"No units found for version {version!r}.", 404)
    counts = dict(
        db.execute(
            select(POIAdminSnapshot.admin_unit_id, func.count(func.distinct(POIAdminSnapshot.poi_id)))
            .where(
                POIAdminSnapshot.boundary_version == version,
                POIAdminSnapshot.admin_unit_id.is_not(None),
            )
            .group_by(POIAdminSnapshot.admin_unit_id)
        ).all()
    )
    unassigned_or_ambiguous = (
        db.scalar(
            select(func.count(func.distinct(POIAdminSnapshot.poi_id))).where(
                POIAdminSnapshot.boundary_version == version,
                POIAdminSnapshot.admin_unit_id.is_(None),
            )
        )
        or 0
    )
    return {
        "version": version,
        "units": [
            {
                "unit_id": u.id,
                "code": u.code,
                "name": u.name,
                "level": u.level,
                "is_historical": u.is_historical,
                "poi_count": counts.get(u.id, 0),
            }
            for u in units
        ],
        "unassigned_or_ambiguous_count": unassigned_or_ambiguous,
        "total_assigned": sum(counts.values()),
    }
