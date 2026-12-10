# ADR-002: Stable POI Identity, Entrance ID & Conditional Slot Nullability

- **Status:** Accepted (`2026-12-10`)
- **Task:** `M0-14`
- **Owners:** `M0`, `M1` (POI/QA), `M5` (Planner/Booking)

## Context & Rationale
Current `pois.id` accepts both UUIDv4 and readable slug strings (`exp-sai-gon-*`), while `itinerary_stops.slot_id` is currently `NOT NULL`. However, urban discovery includes both **bookable scheduled sessions** (`experience_slot`) and **open-access stops / landmarks / transit waypoints** (`poi_visit`, `transit_waypoint`) that have no discrete time-slot row. Furthermore, large landmarks (e.g., Bến Thành Market, Independence Palace) have multiple entrances affecting pedestrian/vehicle routing (`M2`) and 3D pins (`M4`).

## Alternatives Considered
1. **Force synthetic `ExperienceSlot` rows for every free landmark:** Rejected — pollutes capacity/booking tables and misleads availability reporting.
2. **Regenerate all `pois.id` values as pure UUIDs:** Rejected — breaks existing `models_3d/calibration.json` references, bookmarked URLs (`/places/:id`), and existing test fixtures.

## Decision
1. **Stable `poi_id`:** Preserve existing `VARCHAR(36)` IDs as immutable external keys across re-imports; staging promotion (`PlaceImportCandidate`) must resolve or reuse canonical `poi_id` rather than minting duplicates.
2. **First-class `entrance_id` (`M0-20` / `M1`):** Introduce `poi_entrances` (`entrance_id`, `poi_id`, `access_type`, `geom`, `is_primary`) so `M2` snaps routes to actual gates instead of polygon centroids.
3. **Conditional `slot_id` Nullability:** Introduce `stop_type` (`experience_slot` | `poi_visit` | `transit_waypoint`) on `itinerary_stops`; `slot_id` is required when `stop_type = 'experience_slot'` and nullable for `poi_visit` / `transit_waypoint`.

## Consequences & Impact
- **Positive:** Supports both ticketed experiences and free urban landmarks cleanly without breaking existing `/api/pois/{id}` or booking holds.
- **Trade-off / Action:** Planner (`M5`) and `M0-20` frame DDL must enforce a `CHECK` constraint linking `stop_type` and `slot_id` nullability while keeping legacy `slot_id` populated for existing rows.
