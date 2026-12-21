"""H3 cell <-> administrative boundary mapping and core/border/outside classification (M1-38, M1-39)."""

from __future__ import annotations

import math
from collections.abc import Sequence

import h3
from geoalchemy2.elements import WKTElement
from shapely.geometry import MultiPolygon, Polygon, shape
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.admin_geo_entities import M1AdministrativeBoundary, M1AdministrativeUnit, M1AdminH3Lookup
from app.services.catalog.h3_service import (
    PRIMARY_RES,
    ROLLUP_RES,
    SUPPORTED_RESOLUTIONS,
    grid_disk_cells,
    latlng_to_h3,
    validate_h3_cell,
)

# Minimum intersection area (in deg^2) to count a cell as intersecting (filters 0-area tangents).
MIN_CELL_INTERSECT_AREA = 1e-13
CORE_RATIO_TOLERANCE = 0.999999


def _iter_polygons(geom) -> list[Polygon]:
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return [poly for poly in geom.geoms if not poly.is_empty]
    return []


def _cell_polygon_shapely(cell: str) -> Polygon:
    valid = validate_h3_cell(cell)
    boundary = h3.cell_to_boundary(valid)
    ring = [(lon, lat) for lat, lon in boundary]
    if ring and ring[0] != ring[-1]:
        ring.append(ring[0])
    return Polygon(ring)


def _densify_ring_lonlat(coords: Sequence[tuple[float, ...]], max_step_deg: float) -> list[tuple[float, float]]:
    if not coords:
        return []
    points: list[tuple[float, float]] = []
    for idx in range(len(coords) - 1):
        lon0, lat0 = float(coords[idx][0]), float(coords[idx][1])
        lon1, lat1 = float(coords[idx + 1][0]), float(coords[idx + 1][1])
        dist = math.hypot(lon1 - lon0, lat1 - lat0)
        steps = max(1, int(math.ceil(dist / max_step_deg)))
        for s in range(steps):
            t = s / steps
            points.append((lon0 + (lon1 - lon0) * t, lat0 + (lat1 - lat0) * t))
    points.append((float(coords[-1][0]), float(coords[-1][1])))
    return points


def _seed_candidate_cells(geom, res: int) -> set[str]:
    """Generate a guaranteed superset of all H3 cells intersecting `geom`, including slivers, islands, and hole edges."""
    edge_m = float(h3.average_hexagon_edge_length(res, unit="m"))
    max_step_deg = max(1e-5, (edge_m * 0.4) / 111_000.0)
    candidates: set[str] = set()

    for poly in _iter_polygons(geom):
        outer_latlon = [(float(lat), float(lon)) for lon, lat in poly.exterior.coords]
        holes_latlon = [[(float(lat), float(lon)) for lon, lat in ring.coords] for ring in poly.interiors]
        try:
            h3_poly = h3.LatLngPoly(outer_latlon, *holes_latlon)
            for cell in h3.h3shape_to_cells(h3_poly, res):
                candidates.add(str(cell).lower())
        except Exception:
            pass

        # Densify exterior + interior hole rings and expand by 1-ring so boundary slivers are never missed.
        all_rings = [list(poly.exterior.coords), *[list(ring.coords) for ring in poly.interiors]]
        for ring in all_rings:
            for lon, lat in _densify_ring_lonlat(ring, max_step_deg):
                cell = latlng_to_h3(lat, lon, res)
                candidates.update(grid_disk_cells(cell, 1))

        rep = poly.representative_point()
        candidates.update(grid_disk_cells(latlng_to_h3(rep.y, rep.x, res), 1))

    return candidates


def classify_cell_against_geometry(cell: str, geom) -> dict[str, object]:
    """Classify one H3 cell against a polygon geometry as `core`, `border`, or `outside` (M1-39)."""
    valid = validate_h3_cell(cell)
    cell_poly = _cell_polygon_shapely(valid)
    cell_area = cell_poly.area
    if cell_area <= 0 or geom.is_empty or not geom.intersects(cell_poly):
        return {"cell": valid, "classification": "outside", "overlap_ratio": 0.0}

    inter = geom.intersection(cell_poly)
    if inter.area <= MIN_CELL_INTERSECT_AREA:
        return {"cell": valid, "classification": "outside", "overlap_ratio": 0.0}

    ratio = min(1.0, max(0.0, float(inter.area / cell_area)))
    is_core = bool(geom.covers(cell_poly)) or ratio >= CORE_RATIO_TOLERANCE
    return {
        "cell": valid,
        "classification": "core" if is_core else "border",
        "overlap_ratio": round(ratio, 6),
    }


def cover_polygon_with_h3(geom, res: int = PRIMARY_RES) -> dict[str, tuple[str, float]]:
    """Return every H3 cell intersecting `geom` with (`core`|`border`, `overlap_ratio`) (M1-38, M1-39)."""
    if res not in SUPPORTED_RESOLUTIONS:
        raise ValueError(f"Unsupported H3 resolution {res}; expected one of {SUPPORTED_RESOLUTIONS}")
    if geom.is_empty:
        return {}

    covered: dict[str, tuple[str, float]] = {}
    for cell in sorted(_seed_candidate_cells(geom, res)):
        res_info = classify_cell_against_geometry(cell, geom)
        classification = str(res_info["classification"])
        if classification == "outside":
            continue
        covered[cell] = (classification, float(res_info["overlap_ratio"]))
    return covered


def build_admin_h3_lookup_for_version(
    db: Session,
    boundary_version: str,
    resolutions: Sequence[int] = (ROLLUP_RES, PRIMARY_RES),
    *,
    unit_levels: Sequence[str] = ("ward",),
    store_cell_geom: bool = False,
) -> dict[str, object]:
    """Build or refresh `admin_h3_lookup` for a boundary version idempotently (M1-38, M1-39, M1-40)."""
    target_res = sorted({int(r) for r in resolutions})
    for r in target_res:
        if r not in SUPPORTED_RESOLUTIONS:
            raise ValueError(f"Unsupported H3 resolution {r}; expected one of {SUPPORTED_RESOLUTIONS}")

    boundaries = db.execute(
        select(M1AdministrativeBoundary, M1AdministrativeUnit)
        .join(M1AdministrativeUnit, M1AdministrativeUnit.id == M1AdministrativeBoundary.unit_id)
        .where(
            M1AdministrativeBoundary.version == boundary_version,
            M1AdministrativeBoundary.is_valid_geom.is_(True),
            M1AdministrativeUnit.level.in_(list(unit_levels)),
        )
        .order_by(M1AdministrativeUnit.code)
    ).all()

    if not boundaries:
        return {
            "boundary_version": boundary_version,
            "resolutions": target_res,
            "units_indexed": 0,
            "rows_written": 0,
            "core_count": 0,
            "border_count": 0,
            "shared_border_cells": 0,
        }

    # Replace only the target (boundary_version, res) rows; keep all other versions isolated.
    db.execute(
        delete(M1AdminH3Lookup).where(
            M1AdminH3Lookup.boundary_version == boundary_version,
            M1AdminH3Lookup.res.in_(target_res),
        )
    )
    db.flush()

    rows_written = 0
    core_count = 0
    border_count = 0
    units_per_cell: dict[tuple[int, str], set[str]] = {}
    geom_wkt_cache: dict[str, WKTElement] = {}

    for bnd, unit in boundaries:
        if not bnd.raw_geojson:
            continue
        geom = shape(bnd.raw_geojson)
        for res in target_res:
            covered = cover_polygon_with_h3(geom, res=res)
            for cell, (kind, ratio) in covered.items():
                cell_geom_val = None
                if store_cell_geom:
                    if cell not in geom_wkt_cache:
                        cell_mp = MultiPolygon([_cell_polygon_shapely(cell)])
                        geom_wkt_cache[cell] = WKTElement(cell_mp.wkt, srid=4326)
                    cell_geom_val = geom_wkt_cache[cell]

                db.add(
                    M1AdminH3Lookup(
                        cell=cell,
                        res=res,
                        unit_id=unit.id,
                        boundary_version=boundary_version,
                        intersection_type=kind,
                        overlap_ratio=ratio,
                        cell_geom=cell_geom_val,
                    )
                )
                rows_written += 1
                if kind == "core":
                    core_count += 1
                else:
                    border_count += 1
                units_per_cell.setdefault((res, cell), set()).add(unit.id)

    db.flush()
    shared_cells = sum(1 for unit_ids in units_per_cell.values() if len(unit_ids) > 1)
    return {
        "boundary_version": boundary_version,
        "resolutions": target_res,
        "units_indexed": len(boundaries),
        "rows_written": rows_written,
        "core_count": core_count,
        "border_count": border_count,
        "shared_border_cells": shared_cells,
    }
