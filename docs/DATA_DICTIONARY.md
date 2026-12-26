# UrbanNexaAI — Data Dictionary & Canonical Schema Specification

| Field | Value |
|---|---|
| **Document Version** | `1.0.0-m0` |
| **Database Baseline** | PostgreSQL 16 + PostGIS 3.4 (SQLite in test/local dev), Alembic head `0036_stop_pricing` (frame schema `0031`: `docs/schema/frame_ddl.sql`) |
| **Canonical CRS & Spatial Index** | Geometry `SRID 4326` (WGS84), Geography (meters) for metric distance, H3 Resolution `9` (`h3_r9`) |
| **Canonical Timezone & Currency** | `Asia/Ho_Chi_Minh` (`+07:00`, stored UTC `DateTime(timezone=True)`), `VND` (`BigInteger`, integer minorless) |
| **Source Code Reference** | `apps/api/app/models/entities.py`, `apps/api/app/models/insight_entities.py`, `apps/api/app/schemas/` |

> **Status Legend:**  
> - **Existing DB:** Present in current SQLAlchemy ORM (`entities.py`) and Alembic `0030` schema.  
> - **M0-20 / M1–M5 Target:** Standardized foundation contract field scheduled for `M0-20` frame DDL / module migration (`M1`–`M5`).

---

## 1. `POI` (`pois` table)

| Field | Status | Type | Nullable | Unit | Rule / Constraint | Source | Version | Owner |
|---|---|---|---|---|---|---|---|---|
| `id` (`poi_id`) | Existing DB | `VARCHAR(36)` | `NO` | — | PK; UUIDv4 or deterministic canonical ID | `M1` / Ingestion | `data_revision` | `M1` |
| `stable_key` | Frame M0-20 (`0031`) | `VARCHAR(120)` | `YES` | — | Unique canonical slug key bridging legacy UUIDs across `M1`–`M5` | `M0` / `M1` | `data_version` | `M1` |
| `name` | Existing DB | `VARCHAR(180)` | `NO` | — | Indexed display name | OSM / Official / Admin | `data_revision` | `M1` |
| `description` | Existing DB | `TEXT` | `NO` | — | Default `""`; curated overview | Admin / Partner | `data_revision` | `M1` |
| `district` | Existing DB | `VARCHAR(120)` | `YES` | — | Pilot wards/districts (`Tân Định`, `Sài Gòn`, `Bến Thành`, `Cầu Ông Lãnh`, `Quận 1`) | Geocode / Admin | `data_revision` | `M1` |
| `address` | Existing DB | `VARCHAR(300)` | `NO` | — | Normalized street address; default `""` | OSM / Goong / Admin | `data_revision` | `M1` |
| `latitude` | Existing DB | `DOUBLE` | `NO` | degrees | Range `[-90.0, 90.0]` WGS84 | GPS / OSM / Admin | `data_revision` | `M1` |
| `longitude` | Existing DB | `DOUBLE` | `NO` | degrees | Range `[-180.0, 180.0]` WGS84 | GPS / OSM / Admin | `data_revision` | `M1` |
| `geom` | Existing DB | `geometry(Point, 4326)` | `NO` | degrees | PostGIS GiST index (`ix_pois_geom`) | Derived `(lon, lat)` | `data_revision` | `M0`/`M1` |
| `h3_r9` | Frame M0-20 (`0031`) | `VARCHAR(15)` | `YES` | H3 cell | Resolution 9 hex index derived from `(lat, lon)` | `h3.latlng_to_cell(lat, lon, 9)` | `data_version` | `M1` |
| `category` | Existing DB | `VARCHAR(40)` | `NO` | — | Controlled taxonomy (`heritage`, `culture`, `food`, `workshop`, `nature`, `relaxation`); places created by an insight bundle use `cafe`, `an-uong`, `tham-quan`, `shopping`, `giai-tri`, `cho-o`, `nature`, `relaxation` | Admin QA / Insight bundle | `data_revision` | `M1` |
| `opening_hours` | Existing DB | `VARCHAR(200)` | `YES` | — | Canonical weekly schedule or OSM opening-hours string | Evidence / Admin | `data_revision` | `M1` |
| `ticket_price_vnd` | Migration `0036` | `BIGINT` | `YES` | VND | Admission for one adult. `NULL` = unknown, `0` = free. Counts only while an approved source covering it is valid | Approved `evidence` | `data_revision` | `M1` |
| `tags` | Existing DB | `JSONB` | `NO` | — | Default `[]`; search & semantic keywords | Admin / AI Tagger | `data_revision` | `M1`/`M3` |
| `image_urls` | Existing DB | `JSONB` | `NO` | — | Default `[]`; licensed local/remote photo URLs | Commons / Partner | `data_revision` | `M1` |
| `is_in_pilot_polygon` | Existing DB | `BOOLEAN` | `NO` | — | `true` inside Pilot Area boundary | Spatial check | `data_revision` | `M1` |
| `is_landmark` | Existing DB | `BOOLEAN` | `NO` | — | Default `false`; marks 3D Digital Twin landmarks | Admin / `M4` | `data_revision` | `M1`/`M4` |
| `submitted_by_provider_id` | Existing DB | `VARCHAR(36)` | `YES` | — | FK → `providers.id` (`ON DELETE SET NULL`) | Portal Submission | — | `M1` |
| `verification_status` | Existing DB | `VARCHAR(24)` | `NO` | — | `simulated`, `pending`, `verified`, `rejected` (fail-closed); `community` = told by visitors, not checked against a source (`0035`) | Admin QA / Insight bundle | `data_revision` | `M1` |
| `source_attribution` | Existing DB | `TEXT` | `YES` | — | Dataset/attribution credit (e.g., OSM ODbL) | Ingestion | `data_revision` | `M1` |
| `source_url` | Existing DB | `VARCHAR(1000)` | `YES` | — | Provenance reference URI | Ingestion | `data_revision` | `M1` |
| `google_place_id` | Existing DB | `VARCHAR(255)` | `YES` | — | External rating lookup reference only | Matching / Admin | — | `M1` |
| `details` | Existing DB | `JSONB` | `NO` | — | Raw source metadata; not proof of operational verification | Ingestion | `data_revision` | `M1` |
| `data_revision` | Existing DB | `INTEGER` | `NO` | — | Monotonic revision integer (`>= 1`) incremented on verified updates | System | `data_revision` | `M1` |
| `data_version` | Frame M0-20 (`0031`) | `VARCHAR(64)` | `NO` | — | Catalog snapshot version tag (default `'v1'`) | Catalog Release | `data_version` | `M1` |
| `created_at` / `updated_at` | Existing DB | `TIMESTAMPTZ` | `NO` | UTC | Audit timestamps | System | — | `M0` |

### 1.1 `PlaceInsight` (`place_insights` table, `0035_place_insights`)

> What visitors say about a place, at most one row per POI. Written only by `apps/api/scripts/import_insights.py`. The API returns it as `insight`, without the bookkeeping fields.

| Field | Type | Nullable | Rule / Constraint |
|---|---|---|---|
| `poi_id` | `VARCHAR(36)` | `NO` | PK; FK → `pois.id` (`ON DELETE CASCADE`) |
| `source_key` | `VARCHAR(128)` | `NO` | Unique key of the point in the bundle |
| `area` | `VARCHAR(120)` | `NO` | Area code (`q1`, `cholon`, `thaodien`, ...); see `AREAS` in `app/schemas/place_insights.py` |
| `roles` | `JSONB` | `NO` | Role codes; the first one sets the category of a created place |
| `labels` | `JSONB` | `NO` | `{code: "ke" \| "suy"}`: told by a visitor or inferred. Filters count only `ke`. Codes: `packages/shared/src/insight-labels.json` |
| `summary` | `TEXT` | `NO` | Rewritten summary, Vietnamese only |
| `tips` / `cautions` | `JSONB` | `NO` | Up to 3 sentences each, Vietnamese only |
| `people_count` | `INTEGER` | `NO` | Number of people who told about the place (`>= 1`) |
| `latest_month` | `VARCHAR(7)` | `NO` | `YYYY-MM` of the most recent account |
| `position` | `JSONB` | `NO` | `source` (`osm`, `overture`), `ref`, `license` of the coordinates |
| `diet_note` | `TEXT` | `YES` | Fixed sentence, required when a diet label is present |
| `poi_values` | `JSONB` | `NO` | POI columns as last written by the import. A column that now differs was edited by an administrator and is left alone |
| `generated_at` | `TIMESTAMPTZ` | `NO` | When the bundle was made |
| `active` | `BOOLEAN` | `NO` | `false` once the point is missing from the latest bundle |
| `created_poi` | `BOOLEAN` | `NO` | `true` while the import owns the POI it created and may update, archive or reopen it |
| `updated_at` | `TIMESTAMPTZ` | `NO` | Last change of the row |

---

## 2. `Entrance` (`poi_entrances` — M0-20 / M1 Contract)

> Enables accurate pedestrian/vehicle routing (`M2`) and 3D approach pins (`M4`) for multi-gate landmarks (e.g., Bến Thành Market, Independence Palace).

| Field | Status | Type | Nullable | Unit | Rule / Constraint | Source | Version | Owner |
|---|---|---|---|---|---|---|---|---|
| `id` (`entrance_id`) | M0-20 Target | `VARCHAR(36)` | `NO` | — | PK; stable ID linked from `itinerary_stops` & `RouteRequest` | Admin / OSM Gate | `data_revision` | `M1` |
| `poi_id` | M0-20 Target | `VARCHAR(36)` | `NO` | — | FK → `pois.id` (`ON DELETE CASCADE`) | `M1` | `data_revision` | `M1` |
| `label` | M0-20 Target | `VARCHAR(120)` | `NO` | — | Gate name (e.g., `"Cổng chính Công xã Paris"`) | Admin / OSM | `data_revision` | `M1` |
| `access_type` | M0-20 Target | `VARCHAR(32)` | `NO` | — | Enum: `main`, `pedestrian`, `dropoff`, `wheelchair`, `ticket_gate` | Admin / Survey | `data_revision` | `M1` |
| `latitude` / `longitude` | M0-20 Target | `DOUBLE` | `NO` | degrees | WGS84 entry coordinate on street edge | Survey / OSM | `data_revision` | `M1` |
| `geom` | M0-20 Target | `geometry(Point, 4326)` | `NO` | degrees | Spatial index for `M2` nearest-road snapping | Derived | `data_revision` | `M1`/`M2` |
| `is_primary` | M0-20 Target | `BOOLEAN` | `NO` | — | Exactly one primary entrance recommended per active POI | Admin QA | `data_revision` | `M1` |
| `active` | M0-20 Target | `BOOLEAN` | `NO` | — | Inactive gates excluded from routing | Admin QA | `data_revision` | `M1` |

---

## 3. `Footprint` (`poi_footprints` — M0-20 / M1 / M4 Contract)

> Supports building extrusion, GeoJSON overlays (`M4`), and spatial containment/H3 tessellation (`M1`).

| Field | Status | Type | Nullable | Unit | Rule / Constraint | Source | Version | Owner |
|---|---|---|---|---|---|---|---|---|
| `id` (`footprint_id`) | M0-20 Target | `VARCHAR(36)` | `NO` | — | PK; UUIDv4 or OSM way/relation ID | OSM / GIS | `data_revision` | `M1`/`M4` |
| `poi_id` | M0-20 Target | `VARCHAR(36)` | `NO` | — | FK → `pois.id` (`ON DELETE CASCADE`) | `M1` | `data_revision` | `M1` |
| `geom` | M0-20 Target | `geometry(MultiPolygon, 4326)` | `NO` | degrees | Valid closed WGS84 polygon (`ST_IsValid(geom)`) | OSM / Official GIS | `data_revision` | `M1`/`M4` |
| `height_m` | M0-20 Target | `DOUBLE` | `YES` | meters | Positive building height (`> 0`) for 3D extrusion | OSM `height` / Survey | `data_revision` | `M4` |
| `levels` | M0-20 Target | `INTEGER` | `YES` | floors | Positive integer floor count (`>= 1`) | OSM `building:levels` | `data_revision` | `M4` |
| `glb_model_id` | M0-20 Target | `VARCHAR(64)` | `YES` | — | Optional reference to `models_3d/calibration.json` key | `M4` Registry | `data_revision` | `M4` |
| `source_ref` | M0-20 Target | `VARCHAR(255)` | `YES` | — | e.g. `osm:way/123456` | Ingestion | `data_revision` | `M1` |

---

## 4. `Experience` (`experiences` table)

| Field | Status | Type | Nullable | Unit | Rule / Constraint | Source | Version | Owner |
|---|---|---|---|---|---|---|---|---|
| `id` | Existing DB | `VARCHAR(36)` | `NO` | — | PK; UUID or readable slug (`exp-*`) | Provider / Seed | `data_revision` | `M1`/`M5` |
| `poi_id` | Existing DB | `VARCHAR(36)` | `NO` | — | FK → `pois.id` (`ON DELETE CASCADE`) | Catalog | `data_revision` | `M1` |
| `provider_id` | Existing DB | `VARCHAR(36)` | `NO` | — | FK → `providers.id` (`ON DELETE RESTRICT`) | Portal | `data_revision` | `M1` |
| `title` (`name` alias) | Existing DB | `VARCHAR(180)` | `NO` | — | Canonical activity name | Provider / Admin | `data_revision` | `M1` |
| `description` | Existing DB | `TEXT` | `NO` | — | Default `""` | Provider | `data_revision` | `M1` |
| `intent_tags` | Existing DB | `TEXT[]` / `JSON` | `NO` | — | Controlled intent taxonomy (`culture`, `food`, `craft`, `nature`, `relaxation`) | Provider / `EXPERIENCE_TAGGER` | `tagger_prompt_version` | `M1`/`M3` |
| `is_hands_on` / `is_indoor` | Existing DB | `BOOLEAN` | `NO` | — | Used for workshop filtering & weather contingency | Provider / Admin | `data_revision` | `M1`/`M2` |
| `primary_intent` | Existing DB | `VARCHAR(40)` | `YES` | — | Dominant intent tag | AI Tagger / Admin | `tagger_prompt_version` | `M3` |
| `weather_sensitivity` | Existing DB | `VARCHAR(24)` | `YES` | — | `low`, `medium`, `high` | Admin / AI | `tagger_prompt_version` | `M2`/`M3` |
| `duration_min` | Existing DB | `INTEGER` | `NO` | minutes | Positive activity duration (`> 0`) | Provider | `data_revision` | `M5` |
| `price_basis` | Existing DB | `VARCHAR(24)` | `NO` | — | `per_person` or `per_group` | Provider | `data_revision` | `M5` |
| `price_vnd` | Existing DB | `BIGINT` | `NO` | VND | Integer `>= 0` | Provider | `data_revision` | `M5` |
| `verification_status` | Existing DB | `VARCHAR(24)` | `NO` | — | `simulated`, `pending`, `verified`, `rejected` | Admin QA | `data_revision` | `M1` |
| `data_revision` | Existing DB | `INTEGER` | `NO` | — | Monotonic revision (`>= 1`) | System | `data_revision` | `M1` |

---

## 5. `Slot` (`experience_slots` table)

| Field | Status | Type | Nullable | Unit | Rule / Constraint | Source | Version | Owner |
|---|---|---|---|---|---|---|---|---|
| `id` (`slot_id`) | Existing DB | `VARCHAR(36)` | `NO` | — | PK; unique `(experience_id, start_at)` | Provider | `version` | `M1`/`M5` |
| `experience_id` | Existing DB | `VARCHAR(36)` | `NO` | — | FK → `experiences.id` (`ON DELETE CASCADE`) | Provider | `version` | `M1` |
| `start_at` | Existing DB | `TIMESTAMPTZ` | `NO` | UTC | Session start timestamp; `start_at < end_at` | Provider | `version` | `M1`/`M5` |
| `end_at` | Existing DB | `TIMESTAMPTZ` | `NO` | UTC | Session end timestamp | Provider | `version` | `M1`/`M5` |
| `capacity_total` | Existing DB | `INTEGER` | `YES` | seats | Total seats (`>= 0`); `NULL` means capacity unknown | Provider | `version` | `M5` |
| `available_reported` | Existing DB | `INTEGER` | `YES` | seats | Remaining open seats (`>= 0`, `<= capacity_total`) | Provider / Booking Lock | `version` | `M5` |
| `status` | Existing DB | `VARCHAR(24)` | `NO` | — | Check constraint: `open`, `full`, `cancelled`, `available`, `unavailable`, `tentative` | Provider / System | `version` | `M5` |
| `confirmed_at` / `expires_at` | Existing DB | `TIMESTAMPTZ` | `YES` | UTC | Verification freshness window | Evidence / Provider | `version` | `M1` |
| `version` | Existing DB | `INTEGER` | `NO` | — | Optimistic concurrency lock incremented on every seat change | System | `version` | `M0`/`M5` |

---

## 6. `Source` (`evidence`, `place_import_batches`, `place_import_candidates`)

| Entity.Field | Status | Type | Nullable | Unit | Rule / Constraint | Source | Version | Owner |
|---|---|---|---|---|---|---|---|---|
| `evidence.id` | Existing DB | `VARCHAR(36)` | `NO` | — | PK | System | `target_revision` | `M1` |
| `evidence.source_uri` | Existing DB | `VARCHAR(1000)` | `NO` | — | External URL, DOI, or internal file reference | Submitter / Crawler | — | `M1` |
| `evidence.source_type` | Existing DB | `VARCHAR(40)` | `NO` | — | e.g., `osm`, `official`, `field_survey`, `provider_doc` | Ingestion | — | `M1` |
| `evidence.license` | Existing DB | `VARCHAR(120)` | `YES` | — | e.g., `ODbL-1.0`, `CC-BY-4.0`, `CC-BY-SA-4.0`, `CC-BY-NC-4.0` | Manifest | — | `M0`/`M1` |
| `evidence.target_type` / `target_id` | Existing DB | `VARCHAR(24)` / `VARCHAR(36)` | `YES` | — | Polymorphic target (`poi`, `experience`, `slot`) + `target_revision` | System | `target_revision` | `M1` |
| `evidence.verification_status` | Existing DB | `VARCHAR(24)` | `NO` | — | `pending`, `verified`, `rejected`, `expired` | Admin QA | — | `M1` |
| `evidence.proposed_values` | Migration `0036` | `JSONB` | `YES` | — | Values the source states, keyed by POI column. Written to the place only when a person approves the source | `scripts/import_official_places.py` | `target_revision` | `M1` |
| `place_import_batches.source_sha256` | Existing DB | `VARCHAR(64)` | `NO` | hex | Unique SHA-256 of imported file preventing duplicate batch ingestion | Importer | — | `M1` |
| `place_import_candidates.review_status` | Existing DB | `VARCHAR(32)` | `NO` | — | `needs_enrichment`, `ready`, `approved`, `rejected`, `promoted` | Admin QA | — | `M1` |

---

## 7. `Plan` (`itineraries`, `itinerary_stops`, `itinerary_versions`)

| Entity.Field | Status | Type | Nullable | Unit | Rule / Constraint | Source | Version | Owner |
|---|---|---|---|---|---|---|---|---|
| `itineraries.id` (`itinerary_id`) | Existing DB | `VARCHAR(36)` | `NO` | — | PK | Planner | `current_version` | `M5` |
| `itineraries.user_id` | Existing DB | `VARCHAR(36)` | `YES` | — | FK → `users.id` (`ON DELETE SET NULL`) | Auth | — | `M0`/`M5` |
| `itineraries.start_at` / `end_at` | Existing DB | `TIMESTAMPTZ` | `NO` | UTC | Planning window (`start_at < end_at`) | Traveler Request | `current_version` | `M5` |
| `itineraries.group_size` | Existing DB | `INTEGER` | `NO` | pax | `>= 1` | Traveler Request | `current_version` | `M5` |
| `itineraries.budget_vnd` | Existing DB | `BIGINT` | `NO` | VND | Integer `>= 0` | Traveler Request | `current_version` | `M5` |
| `itineraries.estimated_cost_vnd` | Existing DB | `BIGINT` | `NO` | VND | Sum of stop costs (`<= budget_vnd` when feasible) | Solver | `current_version` | `M5` |
| `itineraries.travel_mode` | Existing DB | `VARCHAR(24)` | `NO` | — | `walking`, `motorcycle`, `driving`, `transit` | Traveler Request | `current_version` | `M2`/`M5` |
| `itineraries.status` | Existing DB | `VARCHAR(24)` | `NO` | — | `draft`, `feasible`, `infeasible`, `confirmed`, `completed` | Solver / User | `current_version` | `M5` |
| `itineraries.current_version` / `version` | Existing DB | `INTEGER` | `NO` | — | Monotonic version (`>= 1`) for optimistic updates & rollback | System | `current_version` | `M5` |
| `itineraries.data_version` / `network_version` | Frame M0-20 (`0031`) | `VARCHAR(64)` | `NO` | — | Catalog and routing snapshot identifiers used to build the plan (default `'v1'`) | Planner / `M2` | `current_version` | `M0`/`M5` |
| `itinerary_stops.stop_type` | Frame M0-20 (`0031`) | `VARCHAR(32)` | `NO` | — | Enum: `experience_slot` (`slot_id` & `experience_id` **NOT NULL**), `poi_visit` / `transit_waypoint` (`slot_id` **NULLABLE**) | Planner | `itinerary.version` | `M1`/`M5` |
| `itinerary_stops.slot_id` | Frame M0-20 (`0031`) | `VARCHAR(36)` | `YES` (required if `experience_slot`) | — | FK → `experience_slots.id`; nullable for `poi_visit` / `transit_waypoint` | Planner | `itinerary.version` | `M1`/`M5` |
| `itinerary_stops.entrance_id` | Frame M0-20 (`0031`) | `VARCHAR(36)` | `YES` | — | FK → `poi_entrances.id`; exact arrival/departure gate | Planner / `M1` | `itinerary.version` | `M1`/`M2` |
| `itinerary_stops.stop_order` | Existing DB | `INTEGER` | `NO` | — | Unique `(itinerary_id, stop_order)`, `>= 1` | Solver | `itinerary.version` | `M5` |
| `itinerary_stops.arrival_at` / `departure_at` | Existing DB | `TIMESTAMPTZ` | `NO` | UTC | `arrival_at <= departure_at` | Solver | `itinerary.version` | `M5` |
| `itinerary_stops.cost_basis` | Migration `0036` | `VARCHAR(16)` | `YES` | — | `listed`, `free`, `level` (estimated from a price level), `unknown`. `NULL` on stops saved earlier. The API returns `cost_vnd: null` for `unknown` | Planner | `itinerary.version` | `M5` |
| `itinerary_stops.price_level` | Migration `0036` | `VARCHAR(16)` | `YES` | — | `binh_dan`, `vua`, `thoai_mai`; from visitor stories | Planner | `itinerary.version` | `M5` |
| `itinerary_stops.is_locked` | Existing DB | `BOOLEAN` | `NO` | — | Preserved across dynamic replanning | Traveler | `itinerary.version` | `M5` |

---

## 8. `Leg` (`itinerary_legs` — M0-20 / M2 / M5 Contract)

> Represents directed travel between consecutive stops (`from_stop_id` → `to_stop_id`) in a versioned itinerary. Currently serialized inside route responses (`RouteSegment`); normalized table/contract target in `M0-20`.

| Field | Status | Type | Nullable | Unit | Rule / Constraint | Source | Version | Owner |
|---|---|---|---|---|---|---|---|---|
| `id` (`leg_id`) | M0-20 Target | `VARCHAR(36)` | `NO` | — | PK; UUIDv4 | Planner / `M2` | `network_version` | `M2`/`M5` |
| `itinerary_id` | M0-20 Target | `VARCHAR(36)` | `NO` | — | FK → `itineraries.id` (`ON DELETE CASCADE`) | Planner | `itinerary.version` | `M5` |
| `from_stop_id` / `to_stop_id` | M0-20 Target | `VARCHAR(36)` | `NO` | — | FK → `itinerary_stops.id`; `from_stop_id != to_stop_id` | Planner | `itinerary.version` | `M5` |
| `travel_mode` | M0-20 Target | `VARCHAR(24)` | `NO` | — | `walking`, `motorcycle`, `driving`, `transit` | Request / `M2` | `network_version` | `M2` |
| `departure_at` | M0-20 Target | `TIMESTAMPTZ` | `NO` | UTC | Departure timestamp used for time-dependent ETA | Planner | `network_version` | `M2`/`M5` |
| `distance_m` | M0-20 Target | `INTEGER` | `YES` | meters | Non-negative (`>= 0`); `NULL` when `status = 'unavailable'` | Goong / OSRM / Haversine | `network_version` | `M2` |
| `duration_s` | M0-20 Target | `INTEGER` | `YES` | seconds | Non-negative (`>= 0`); `NULL` when `status = 'unavailable'` | Goong / OSRM / Haversine | `network_version` | `M2` |
| `status` | M0-20 Target | `VARCHAR(24)` | `NO` | — | `ok`, `fallback_haversine`, `unavailable` | `M2` Routing | `network_version` | `M2` |
| `polyline` | M0-20 Target | `TEXT` | `YES` | encoded / GeoJSON | Route geometry for `M4` map rendering | `M2` Routing | `network_version` | `M2`/`M4` |
| `network_version` | M0-20 Target | `VARCHAR(64)` | `NO` | — | Routing graph / provider snapshot identifier | `M2` Routing | `network_version` | `M2` |

---

## 9. `Booking` (`bookings` & `payment_transactions` tables)

| Entity.Field | Status | Type | Nullable | Unit | Rule / Constraint | Source | Version | Owner |
|---|---|---|---|---|---|---|---|---|
| `bookings.id` | Existing DB | `VARCHAR(36)` | `NO` | — | PK | System | — | `M5` |
| `bookings.user_id` | Existing DB | `VARCHAR(36)` | `NO` | — | FK → `users.id` (`RESTRICT`); requires verified email | Auth | — | `M0`/`M5` |
| `bookings.provider_id` | Existing DB | `VARCHAR(36)` | `NO` | — | FK → `providers.id` (`RESTRICT`) | Experience | — | `M5` |
| `bookings.itinerary_id` / `itinerary_stop_id` | Existing DB | `VARCHAR(36)` | `YES` | — | FK → `itineraries.id` / `itinerary_stops.id` (`SET NULL`) | Request | — | `M5` |
| `bookings.experience_id` / `slot_id` | Existing DB | `VARCHAR(36)` | `NO` | — | FK → `experiences.id` / `experience_slots.id` (`RESTRICT`) | Request | `slot.version` | `M5` |
| `bookings.quantity` | Existing DB | `INTEGER` | `NO` | pax | Check: `1 <= quantity <= 10000` | Request | — | `M5` |
| `bookings.amount_vnd` | Existing DB | `BIGINT` | `NO` | VND | Check: `amount_vnd >= 0` | Price × Quantity | — | `M5` |
| `bookings.currency` | Existing DB | `CHAR(3)` | `NO` | ISO 4217 | Default `"VND"` | System | — | `M5` |
| `bookings.status` | Existing DB | `VARCHAR(32)` | `NO` | — | `pending_provider`, `awaiting_payment`, `confirmed`, `rejected`, `cancelled`, `expired`, `cancellation_requested`, `refund_pending`, `refunded` | State Machine | — | `M5` |
| `bookings.hold_expires_at` | Existing DB | `TIMESTAMPTZ` | `YES` | UTC | 15-minute hold expiry (`created_at + 15m`) | System | — | `M5` |
| `payment_transactions.provider` | Existing DB | `VARCHAR(40)` | `NO` | — | `vnpay`, `momo`, `unconfigured` | Config | — | `M5` |
| `payment_transactions.idempotency_key` | Existing DB | `VARCHAR(100)` | `NO` | — | Unique constraint preventing duplicate checkout | System | — | `M5` |
| `payment_transactions.amount_vnd` | Existing DB | `BIGINT` | `NO` | VND | Check: `>= 0`; must equal booking/deposit amount on IPN | Booking / Quote | — | `M5` |
| `payment_transactions.status` | Existing DB | `VARCHAR(24)` | `NO` | — | `created`, `pending`, `succeeded`, `failed`, `refund_pending`, `refunded` | Gateway IPN | — | `M5` |

---

## 10. Cross-Module Schema Sign-Off Matrix (`M1`–`M5`)

| Module | Entities / Fields Owned or Consumed | M0 Review Status |
|---|---|---|
| **M1 (POI & QA)** | Owns `POI`, `Entrance`, `Footprint` (metadata), `Experience`, `Slot` metadata, `Source` (`evidence`, `place_import_*`), `h3_r9`, and business migrations | Ready for M1 review |
| **M2 (Routing & Matrix)** | Consumes `POI`/`Entrance` coords (`SRID 4326`); owns `Leg` (`distance_m`, `duration_s`, `departure_at`, `status`, `network_version`) | Ready for M2 review |
| **M3 (AI Concierge & ML)** | Consumes `POI`/`Experience` tags & `intent_similarities`; owns `tagger_prompt_version`, `session_revision` (`trips`) | Ready for M3 review |
| **M4 (3D GeoViz & Map UI)** | Consumes `POI`/`Entrance`/`Leg.polyline`; owns `Footprint.height_m`/`levels`/`glb_model_id`, `models_3d/calibration.json` | Ready for M4 review |
| **M5 (Planner, Booking & B2B)** | Consumes `ExperienceSlot`, `Leg`; owns `Plan` (`itineraries`, `itinerary_stops`, `itinerary_versions`), `Booking`, `PaymentTransaction`, `Quote` | Ready for M5 review |
