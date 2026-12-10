-- UrbanNexaAI M0-20 Canonical Frame DDL (PostgreSQL 16 + PostGIS 3.4)
-- Migration baseline: apps/api/migrations/versions/0031_m0_frame_schema.py
-- Governance rule: M0 owns this shared core frame schema and legacy bridge;
-- M1 owns domain/business migrations on POI/Entrance/Footprint/Catalog tables.

CREATE EXTENSION IF NOT EXISTS postgis;

-- 1. POI stable identity, H3 R9 spatial index & dataset version extensions
ALTER TABLE pois
    ADD COLUMN IF NOT EXISTS stable_key VARCHAR(120),
    ADD COLUMN IF NOT EXISTS h3_r9 VARCHAR(15),
    ADD COLUMN IF NOT EXISTS data_version VARCHAR(64) NOT NULL DEFAULT 'v1';

ALTER TABLE pois
    ADD CONSTRAINT uq_pois_stable_key UNIQUE (stable_key);

CREATE INDEX IF NOT EXISTS ix_pois_h3_r9 ON pois (h3_r9);

-- 2. POI Entrances (pedestrian/vehicle access gates with PostGIS SRID 4326 POINT)
CREATE TABLE IF NOT EXISTS poi_entrances (
    id VARCHAR(36) PRIMARY KEY,
    poi_id VARCHAR(36) NOT NULL REFERENCES pois(id) ON DELETE CASCADE,
    label VARCHAR(120) NOT NULL,
    access_type VARCHAR(32) NOT NULL DEFAULT 'main',
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    geom geometry(Point, 4326) NOT NULL,
    is_primary BOOLEAN NOT NULL DEFAULT TRUE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT ck_poi_entrances_access_type
        CHECK (access_type IN ('main', 'pedestrian', 'dropoff', 'wheelchair', 'ticket_gate'))
);

CREATE INDEX IF NOT EXISTS ix_poi_entrances_poi_id ON poi_entrances (poi_id);
CREATE INDEX IF NOT EXISTS ix_poi_entrances_geom ON poi_entrances USING GIST (geom);

-- 3. POI Footprints (3D GeoViz & OSM building footprints in PostGIS SRID 4326 MultiPolygon)
CREATE TABLE IF NOT EXISTS poi_footprints (
    id VARCHAR(36) PRIMARY KEY,
    poi_id VARCHAR(36) NOT NULL REFERENCES pois(id) ON DELETE CASCADE,
    geom geometry(MultiPolygon, 4326) NOT NULL,
    height_m DOUBLE PRECISION,
    levels INTEGER,
    glb_model_id VARCHAR(64),
    source_ref VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_poi_footprints_poi_id ON poi_footprints (poi_id);
CREATE INDEX IF NOT EXISTS ix_poi_footprints_geom ON poi_footprints USING GIST (geom);

-- 4. Itinerary & Version snapshot provenance (data_version + network_version)
ALTER TABLE itineraries
    ADD COLUMN IF NOT EXISTS data_version VARCHAR(64) NOT NULL DEFAULT 'v1',
    ADD COLUMN IF NOT EXISTS network_version VARCHAR(64) NOT NULL DEFAULT 'v1';

ALTER TABLE itinerary_versions
    ADD COLUMN IF NOT EXISTS data_version VARCHAR(64) NOT NULL DEFAULT 'v1',
    ADD COLUMN IF NOT EXISTS network_version VARCHAR(64) NOT NULL DEFAULT 'v1';

-- 5. Itinerary Stops: slot_id / experience_id nullable according to stop_type, entrance_id & legacy bridge
ALTER TABLE itinerary_stops
    ADD COLUMN IF NOT EXISTS stop_type VARCHAR(32) NOT NULL DEFAULT 'experience_slot',
    ADD COLUMN IF NOT EXISTS entrance_id VARCHAR(36) REFERENCES poi_entrances(id) ON DELETE SET NULL;

ALTER TABLE itinerary_stops
    ALTER COLUMN experience_id DROP NOT NULL,
    ALTER COLUMN slot_id DROP NOT NULL;

ALTER TABLE itinerary_stops
    ADD CONSTRAINT ck_itinerary_stops_stop_type
        CHECK (stop_type IN ('experience_slot', 'poi_visit', 'transit_waypoint')),
    ADD CONSTRAINT ck_itinerary_stops_slot_required
        CHECK (stop_type <> 'experience_slot' OR (slot_id IS NOT NULL AND experience_id IS NOT NULL));

CREATE INDEX IF NOT EXISTS ix_itinerary_stops_entrance_id ON itinerary_stops (entrance_id);
-- Legacy bridge columns preserved: position, start_at, end_at, locked

-- 6. Itinerary Legs (M2 Routing -> M5 Planner -> M4 Map Rendering contract)
CREATE TABLE IF NOT EXISTS itinerary_legs (
    id VARCHAR(36) PRIMARY KEY,
    itinerary_id VARCHAR(36) NOT NULL REFERENCES itineraries(id) ON DELETE CASCADE,
    itinerary_version INTEGER NOT NULL DEFAULT 1,
    leg_order INTEGER NOT NULL,
    from_stop_id VARCHAR(36) NOT NULL REFERENCES itinerary_stops(id) ON DELETE CASCADE,
    to_stop_id VARCHAR(36) NOT NULL REFERENCES itinerary_stops(id) ON DELETE CASCADE,
    from_entrance_id VARCHAR(36) REFERENCES poi_entrances(id) ON DELETE SET NULL,
    to_entrance_id VARCHAR(36) REFERENCES poi_entrances(id) ON DELETE SET NULL,
    travel_mode VARCHAR(24) NOT NULL DEFAULT 'driving',
    departure_at TIMESTAMPTZ NOT NULL,
    distance_m INTEGER,
    duration_s INTEGER,
    status VARCHAR(24) NOT NULL DEFAULT 'ok',
    polyline TEXT,
    data_version VARCHAR(64) NOT NULL DEFAULT 'v1',
    network_version VARCHAR(64) NOT NULL DEFAULT 'v1',
    created_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT uq_itinerary_leg_version_order UNIQUE (itinerary_id, itinerary_version, leg_order),
    CONSTRAINT ck_itinerary_legs_distinct_stops CHECK (from_stop_id <> to_stop_id),
    CONSTRAINT ck_itinerary_legs_distance_non_neg CHECK (distance_m IS NULL OR distance_m >= 0),
    CONSTRAINT ck_itinerary_legs_duration_non_neg CHECK (duration_s IS NULL OR duration_s >= 0),
    CONSTRAINT ck_itinerary_legs_status CHECK (status IN ('ok', 'fallback_haversine', 'unavailable'))
);

CREATE INDEX IF NOT EXISTS ix_itinerary_legs_itinerary_id ON itinerary_legs (itinerary_id);
CREATE INDEX IF NOT EXISTS ix_itinerary_legs_from_stop_id ON itinerary_legs (from_stop_id);
CREATE INDEX IF NOT EXISTS ix_itinerary_legs_to_stop_id ON itinerary_legs (to_stop_id);
