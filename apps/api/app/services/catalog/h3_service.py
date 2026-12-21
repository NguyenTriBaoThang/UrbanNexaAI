"""Multi-resolution H3 spatial index service for UrbanNexaAI (M1-37).

Convention:
- R9 (`PRIMARY_RES = 9`): canonical operational POI index (~174 m edge).
- R8 (`ROLLUP_RES = 8`): logical parent roll-up for ward/cluster aggregation.
- R7 (`OVERVIEW_RES = 7`): macro city overview.
- R10 / R11 (`DETAIL_RESOLUTIONS`): high-zoom detail cells.

Crucially, roll-up from R9 to R8/R7 uses `cell_to_parent(r9_cell, target_res)`
(logical parent) rather than re-quantizing coordinates directly at R8/R7, because
H3 aperture-7 boundaries are non-congruent; this guarantees `sum(R8) == sum(R9)`
without double counting or orphan drift.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping

import h3

OVERVIEW_RES = 7
ROLLUP_RES = 8
PRIMARY_RES = 9
DETAIL_RESOLUTIONS = (10, 11)
SUPPORTED_RESOLUTIONS = (7, 8, 9, 10, 11)


def validate_coordinates(latitude: float, longitude: float) -> tuple[float, float]:
    """Validate WGS84 (latitude, longitude) bounds and finiteness."""
    if isinstance(latitude, bool) or isinstance(longitude, bool):
        raise ValueError("Coordinates must be numeric floats, not booleans.")
    lat = float(latitude)
    lon = float(longitude)
    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise ValueError("Coordinates must be finite numbers.")
    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"Latitude out of WGS84 range [-90, 90]: {lat}")
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"Longitude out of WGS84 range [-180, 180]: {lon}")
    return lat, lon


def validate_h3_cell(cell: str, expected_res: int | None = None) -> str:
    """Validate and normalize an H3 index string, ensuring text representation."""
    if not isinstance(cell, str):
        raise ValueError("H3 cell identifier must be stored and passed as text.")
    normalized = cell.strip().lower()
    if not normalized or not h3.is_valid_cell(normalized):
        raise ValueError(f"Invalid H3 cell identifier: {cell!r}")
    res = h3.get_resolution(normalized)
    if expected_res is not None and res != expected_res:
        raise ValueError(f"Expected H3 resolution {expected_res}, got {res} for {normalized}")
    return normalized


def get_cell_resolution(cell: str) -> int:
    """Return H3 resolution of a validated cell string."""
    return int(h3.get_resolution(validate_h3_cell(cell)))


def latlng_to_h3(latitude: float, longitude: float, res: int = PRIMARY_RES) -> str:
    """Compute canonical lowercase text H3 cell ID for WGS84 coordinates."""
    if res not in SUPPORTED_RESOLUTIONS:
        raise ValueError(f"Unsupported H3 resolution {res}; expected one of {SUPPORTED_RESOLUTIONS}")
    lat, lon = validate_coordinates(latitude, longitude)
    return str(h3.latlng_to_cell(lat, lon, res)).lower()


def parent_cell(cell: str, target_res: int = ROLLUP_RES) -> str:
    """Return logical parent H3 cell at a coarser resolution."""
    valid = validate_h3_cell(cell)
    current_res = h3.get_resolution(valid)
    if target_res > current_res:
        raise ValueError(f"Target parent resolution {target_res} must be <= cell resolution {current_res}")
    if target_res == current_res:
        return valid
    return str(h3.cell_to_parent(valid, target_res)).lower()


def children_cells(cell: str, target_res: int = PRIMARY_RES) -> list[str]:
    """Return sorted direct/descendant H3 child cells at a finer resolution."""
    valid = validate_h3_cell(cell)
    current_res = h3.get_resolution(valid)
    if target_res < current_res:
        raise ValueError(f"Target child resolution {target_res} must be >= cell resolution {current_res}")
    if target_res == current_res:
        return [valid]
    return sorted(str(child).lower() for child in h3.cell_to_children(valid, target_res))


def resolution_for_zoom(zoom: float) -> int:
    """Map web map zoom level to canonical H3 resolution (R7..R11)."""
    if zoom < 12.0:
        return OVERVIEW_RES
    if zoom < 14.0:
        return ROLLUP_RES
    if zoom < 16.0:
        return PRIMARY_RES
    if zoom < 17.5:
        return 10
    return 11


def compute_h3_hierarchy(latitude: float, longitude: float, zoom: float | None = None) -> dict[str, object]:
    """Compute direct cells and logical parent roll-ups for a WGS84 point.

    Distinguishes:
    - `direct`: cells computed directly via `latlng_to_cell` at R9/R10/R11 (and direct R7/R8 for comparison).
    - `logical_parents`: coarser cells derived strictly via `cell_to_parent(h3_r9, res)` for roll-up integrity.
    """
    r9 = latlng_to_h3(latitude, longitude, PRIMARY_RES)
    r10 = latlng_to_h3(latitude, longitude, 10)
    r11 = latlng_to_h3(latitude, longitude, 11)
    direct_r8 = latlng_to_h3(latitude, longitude, ROLLUP_RES)
    direct_r7 = latlng_to_h3(latitude, longitude, OVERVIEW_RES)

    logical_r8 = parent_cell(r9, ROLLUP_RES)
    logical_r7 = parent_cell(r9, OVERVIEW_RES)
    active_res = resolution_for_zoom(zoom) if zoom is not None else PRIMARY_RES

    return {
        "primary_res": PRIMARY_RES,
        "h3_r9": r9,
        "active_res": active_res,
        "active_cell": {
            7: logical_r7,
            8: logical_r8,
            9: r9,
            10: r10,
            11: r11,
        }[active_res],
        "direct": {
            "r7": direct_r7,
            "r8": direct_r8,
            "r9": r9,
            "r10": r10,
            "r11": r11,
        },
        "logical_parents": {
            "from_res": PRIMARY_RES,
            "r8": logical_r8,
            "r7": logical_r7,
            "matches_direct_r8": logical_r8 == direct_r8,
            "matches_direct_r7": logical_r7 == direct_r7,
        },
    }


def rollup_counts_from_r9(
    r9_counts: Mapping[str, int] | Iterable[tuple[str, int]],
    target_res: int = ROLLUP_RES,
) -> dict[str, int]:
    """Roll up distinct R9 cell counts into logical R8/R7 parent cells without double counting."""
    if target_res not in (OVERVIEW_RES, ROLLUP_RES, PRIMARY_RES):
        raise ValueError(f"Roll-up target resolution must be 7, 8, or 9; got {target_res}")
    items = r9_counts.items() if isinstance(r9_counts, Mapping) else r9_counts
    dedup_r9: dict[str, int] = {}
    for cell, count in items:
        valid_r9 = validate_h3_cell(cell, expected_res=PRIMARY_RES)
        if count < 0:
            raise ValueError(f"Cell count cannot be negative: {count}")
        dedup_r9[valid_r9] = dedup_r9.get(valid_r9, 0) + int(count)

    rolled: dict[str, int] = defaultdict(int)
    for r9_cell, count in dedup_r9.items():
        target_cell = r9_cell if target_res == PRIMARY_RES else parent_cell(r9_cell, target_res)
        rolled[target_cell] += count
    return dict(sorted(rolled.items()))


def rollup_unique_pois(
    poi_cells: Iterable[tuple[str, str]],
    target_res: int = ROLLUP_RES,
) -> dict[str, int]:
    """Count distinct POI IDs per logical H3 parent cell so duplicate rows never double count."""
    if target_res not in (OVERVIEW_RES, ROLLUP_RES, PRIMARY_RES):
        raise ValueError(f"Roll-up target resolution must be 7, 8, or 9; got {target_res}")
    buckets: dict[str, set[str]] = defaultdict(set)
    seen_pois: set[str] = set()
    for poi_id, r9_cell in poi_cells:
        if poi_id in seen_pois:
            continue
        valid_r9 = validate_h3_cell(r9_cell, expected_res=PRIMARY_RES)
        seen_pois.add(poi_id)
        target = valid_r9 if target_res == PRIMARY_RES else parent_cell(valid_r9, target_res)
        buckets[target].add(poi_id)
    return {cell: len(ids) for cell, ids in sorted(buckets.items())}


def grid_disk_cells(center_cell: str, k: int = 1) -> list[str]:
    """Return sorted H3 cells within grid distance k of `center_cell`."""
    if k < 0:
        raise ValueError("Grid disk radius k must be >= 0")
    valid = validate_h3_cell(center_cell)
    return sorted(str(cell).lower() for cell in h3.grid_disk(valid, k))


def cell_boundary_geojson(cell: str) -> dict:
    """Return GeoJSON Polygon geometry (lon, lat coordinate order) for an H3 cell."""
    valid = validate_h3_cell(cell)
    boundary = h3.cell_to_boundary(valid)
    ring = [[round(lon, 7), round(lat, 7)] for lat, lon in boundary]
    if ring and ring[0] != ring[-1]:
        ring.append(ring[0])
    return {"type": "Polygon", "coordinates": [ring]}


def cells_to_geojson_feature_collection(
    cells: Iterable[str | tuple[str, dict]],
) -> dict:
    """Serialize H3 cells (optionally paired with property dicts) to GeoJSON FeatureCollection."""
    features = []
    for item in cells:
        if isinstance(item, tuple):
            cell_id, props = item
        else:
            cell_id, props = item, {}
        valid = validate_h3_cell(cell_id)
        lat, lon = h3.cell_to_latlng(valid)
        features.append(
            {
                "type": "Feature",
                "id": valid,
                "geometry": cell_boundary_geojson(valid),
                "properties": {
                    "h3_cell": valid,
                    "res": h3.get_resolution(valid),
                    "center": [round(lon, 7), round(lat, 7)],
                    **props,
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}
