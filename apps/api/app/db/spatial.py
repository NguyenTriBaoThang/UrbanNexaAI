"""Canonical PostGIS / WGS84 spatial primitives for UrbanNexaAI.

Geometry columns standardize on SRID 4326 (WGS84 lon/lat) for storage and map
projection, while metric distance calculations cast to PostGIS ``geography``
(meters on the WGS84 spheroid) with a Python geodesic fallback for SQLite tests.
"""

from __future__ import annotations

import math

from geoalchemy2 import Geography, Geometry
from sqlalchemy import Dialect, String, Text, TypeDecorator, cast, func
from sqlalchemy.sql.elements import ColumnElement

SRID_WGS84 = 4326
EARTH_RADIUS_METERS = 6_371_008.8


class PointGeometry(TypeDecorator[object]):
    """PostGIS POINT geometry (SRID 4326) in PostgreSQL; WKT string in SQLite."""

    impl = String
    cache_ok = True
    geometry_type = "POINT"
    srid = SRID_WGS84
    dimension = 2
    spatial_index = False
    use_typmod = True
    use_N_D_index = False

    def load_dialect_impl(self, dialect: Dialect | None):
        if dialect is None:
            return Geometry("POINT", srid=SRID_WGS84, spatial_index=False)
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Geometry("POINT", srid=SRID_WGS84, spatial_index=False))
        return dialect.type_descriptor(String())

    def process_bind_param(self, value: object, dialect: Dialect) -> object:
        if value is not None and dialect.name != "postgresql":
            return getattr(value, "data", value)
        return value


class PointGeography(TypeDecorator[object]):
    """PostGIS POINT geography (SRID 4326, meters) in PostgreSQL; WKT string in SQLite."""

    impl = String
    cache_ok = True
    geometry_type = "POINT"
    srid = SRID_WGS84
    dimension = 2
    spatial_index = False
    use_typmod = True
    use_N_D_index = False

    def load_dialect_impl(self, dialect: Dialect | None):
        if dialect is None:
            return Geography("POINT", srid=SRID_WGS84, spatial_index=False)
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Geography("POINT", srid=SRID_WGS84, spatial_index=False))
        return dialect.type_descriptor(String())

    def process_bind_param(self, value: object, dialect: Dialect) -> object:
        if value is not None and dialect.name != "postgresql":
            return getattr(value, "data", value)
        return value


class MultiPolygonGeometry(TypeDecorator[object]):
    """PostGIS MULTIPOLYGON geometry (SRID 4326) in PostgreSQL; WKT/GeoJSON text in SQLite."""

    impl = Text
    cache_ok = True
    geometry_type = "MULTIPOLYGON"
    srid = SRID_WGS84
    dimension = 2
    spatial_index = False
    use_typmod = True
    use_N_D_index = False

    def load_dialect_impl(self, dialect: Dialect | None):
        if dialect is None:
            return Geometry("MULTIPOLYGON", srid=SRID_WGS84, spatial_index=False)
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Geometry("MULTIPOLYGON", srid=SRID_WGS84, spatial_index=False))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: object, dialect: Dialect) -> object:
        if value is not None and dialect.name != "postgresql":
            return getattr(value, "data", value)
        return value


def as_geography(geom_expr: ColumnElement[object]) -> ColumnElement[object]:
    """Cast an SRID 4326 geometry expression to PostGIS geography for meter operations."""
    return cast(geom_expr, Geography("POINT", srid=SRID_WGS84, spatial_index=False))


def distance_meters_expr(geom_a: ColumnElement[object], geom_b: ColumnElement[object]) -> ColumnElement[float]:
    """PostGIS ``ST_Distance`` over ``geography`` returning exact spheroidal meters."""
    return func.ST_Distance(as_geography(geom_a), as_geography(geom_b))


def make_point_wkt(longitude: float, latitude: float) -> str:
    """Validate WGS84 coordinates and return an EWKT-compatible POINT string."""
    if not (-180.0 <= longitude <= 180.0):
        raise ValueError(f"Longitude out of WGS84 bounds [-180, 180]: {longitude}")
    if not (-90.0 <= latitude <= 90.0):
        raise ValueError(f"Latitude out of WGS84 bounds [-90, 90]: {latitude}")
    return f"POINT({longitude} {latitude})"


def geodesic_distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in meters using the IUGG mean Earth radius."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * (math.sin(d_lambda / 2.0) ** 2)
    return 2.0 * EARTH_RADIUS_METERS * math.asin(min(1.0, math.sqrt(a)))
