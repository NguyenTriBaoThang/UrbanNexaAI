# ADR-003: Spatial Indexing with H3 Resolution 9 on PostGIS SRID 4326

- **Status:** Accepted (`2026-12-10`)
- **Task:** `M0-14`
- **Owners:** `M1` (POI/QA), `M2` (Routing/Flood), `M4` (3D GeoViz)

## Context & Rationale
`pois.geom` uses PostGIS `geometry(Point, 4326)` with a GiST index, which excels at exact distance/containment queries. However, `M1` QA coverage monitoring, `M2` spatial bucketing/flood aggregation, and `M4` 3D heatmap overlays require uniform hexagonal spatial aggregation across the HCMC pilot wards (**Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh**).

## Alternatives Considered
1. **PostGIS `ST_SnapToGrid` / rectangular lat-lon grid:** Rejected — rectangular cells distort area/distance across latitudes and lack standard multi-resolution parent/child hierarchy.
2. **H3 Resolution 7 or 8 (~5 km² / ~0.74 km² per hex):** Rejected — too coarse for walkable urban District 1/pilot blocks where multiple POIs sit within 200 m of each other.
3. **H3 Resolution 10 (~0.015 km²):** Rejected — overly fragmented for city-scale POI density and cache keys.

## Decision
Adopt **Uber H3 Resolution 9** (`h3_r9`, `VARCHAR(15)`, ~0.105 km² / ~174 m edge length) as the canonical discrete spatial cell index on `pois` and QA/heatmap aggregations, derived deterministically from WGS84 `(latitude, longitude)` (`SRID 4326`). Exact metric calculations continue to use PostGIS `geography` (`meters`).

## Consequences & Impact
- **Positive:** Fast O(1) cell lookups, uniform k-ring neighborhood queries, and direct visual alignment with `M4` H3 heatmap layers.
- **Trade-off / Action:** `M1` populates and backfills `h3_r9` during POI staging promotion and keeps `h3_r9` synchronized whenever coordinates change.
