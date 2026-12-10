# ADR-004: Router Abstraction (`RouteRequest` / `MatrixResult` in Meters & Seconds)

- **Status:** Accepted (`2026-12-10`)
- **Task:** `M0-14`
- **Owners:** `M2` (Routing/Matrix), `M5` (Planner)

## Context & Rationale
Currently, `apps/api/app/adapters/routing/goong.py` couples Goong Directions API calls with `RoutingService`. During `M0-03` smoke testing without live Goong credentials in DB/env, planner endpoints returned `503 ROUTING_NOT_CONFIGURED`. Meanwhile, `M2` will integrate time-dependent matrices, OSRM/GraphHopper or Goong backends, and flood-aware routing without rewriting `M5` solver logic.

## Alternatives Considered
1. **Call Goong Maps SDK directly inside `PlannerService`:** Rejected — prevents unit/offline testing and locks the platform to a single vendor.
2. **Return mixed units (`km` and `minutes`) per provider:** Rejected — introduces rounding errors and unit bugs across `M2`, `M4`, and `M5`.

## Decision
Standardize a provider-agnostic `RoutingProvider` abstraction (`M2` contract):
- **Input (`RouteRequest`):** `origins`, `destinations` (referencing `poi_id`/`entrance_id` + WGS84), `travel_mode`, `departure_at` (offset-aware ISO 8601).
- **Output (`MatrixResult`):** `distance_m` (**meters**, integer), `duration_s` (**seconds**, integer), `status` (`"ok"` | `"fallback_haversine"` | `"unavailable"`), `network_version`, and optional `polyline`.
- **Fallback Policy:** When external providers are unconfigured in dev/test, `MockRoutingProvider` or explicit `"unavailable"` cell statuses prevent silent crashes while distinguishing real road geometry from estimates.

## Consequences & Impact
- **Positive:** Decouples `M5` solver and `M4` map rendering from vendor API changes; enables deterministic testing via mocks (`M0-24`).
- **Trade-off / Action:** `M2` must normalize any third-party units (`km`, `min`) at the adapter boundary before returning `MatrixResult`.
