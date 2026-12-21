# UrbanNexaAI — Cross-Module Contracts & Breaking Change Governance (`M0-29`)

Authoritative ownership, API/fixture contracts, and breaking-change approval rules for modules `M1`–`M5`.

- **Machine-Readable Registry:** [module_contracts.json](./module_contracts.json)
- **Frozen Fixtures (`M1`–`M5`):** [fixtures/m0_contracts.json](./fixtures/m0_contracts.json)
- **Standalone Mock API Dispatcher:** [mock_api_server.py](../../scripts/mock_api_server.py)
- **Frontend Shared Contracts & Mock Store:** [contracts.ts](../../packages/shared/src/contracts.ts), [store.ts](../../packages/shared/src/store.ts), [mocks.ts](../../packages/shared/src/mocks.ts)

---

## 1. Locked Module Ownership, Endpoints & Fixtures (`M1`–`M5`)

| Module | Owner Role & Reviewer | Architectural Key | Core Contracts / Entities | Shared Fixtures | Mock & Live Coverage |
|---|---|---|---|---|---|
| **M1** | M1 Data Lead (`@NguyenTriBaoThang`) | `catalog` | `POI`, `Entrance` (`entrance_id`), `ExperienceSlot`, `h3_r9`, `data_version` | `m1_poi_slot`, `pilot_catalog_pois`, `pilot_entrances` | `GET /api/pois`, `GET /api/pois/{poi_id}`, `GET /api/pois/{poi_id}/entrances`, `GET /api/experiences` |
| **M2** | M2 Routing Lead (`@NguyenTriBaoThang`) | `routing` | [RouteRequest, RouteResult, MatrixRequest, MatrixResult](./m2_routing.schema.json) (`distance_m`, `duration_sec`, `status`, `network_version`) | `m2_route_request`, `m2_matrix_result` | `GET /api/routing/capabilities`, `POST /api/routing/route`, `POST /api/routing/matrix` (mock), `POST /api/routing/road` (legacy) |
| **M3** | M3 AI/ML Lead (`@NguyenTriBaoThang`) | `chat` | `StructuredTripRequest`, `session_revision`, offline fallback reply | `m3_structured_trip_request`, `m3_chat_mock_reply` | `GET /api/chat/status`, `POST /api/chat/message`, `POST /api/trips/structured` |
| **M4** | M4 GeoViz Lead (`@NguyenTriBaoThang`) | `geoviz` | `GeoVizCalibration`, GLB model link to `poi_id`, shared POI/entrance store | `m4_geoviz_registry` | `GET /api/models-3d/calibration`, `GET /api/journey/pilot` |
| **M5** | M5 Planner/Booking Lead (`@NguyenTriBaoThang`) | `planner` | `PlanPreview`, `ItineraryStop` (`slot_id` nullable), `ItineraryLeg`, idempotent `Booking` | `m5_plan_preview` | `POST /api/itineraries/preview`, `POST /api/itineraries/plan`, `POST /api/bookings`, `GET /api/payments/status` |

---

## 2. Mandatory Breaking-Change Governance (4 Gates)

Any PR introducing a **breaking change** to shared APIs ([openapi.json](../openapi.json)), PostgreSQL core tables ([DATA_DICTIONARY.md](../DATA_DICTIONARY.md)), TypeScript contracts ([packages/shared](../../packages/shared/src/contracts.ts)), or shared store state **MUST** satisfy all four requirements before merge:

1. **Architecture Decision Record (`ADR`):** Create a numbered ADR under [docs/adr/](../adr/README.md) stating why the change is needed, alternatives considered, and impact across `M1`–`M5`.
2. **Mandatory Codeowner Review:** Tag `@NguyenTriBaoThang` and affected module leads via [.github/CODEOWNERS](../../.github/CODEOWNERS) + complete the Contract Impact checklist in [.github/PULL_REQUEST_TEMPLATE.md](../../.github/PULL_REQUEST_TEMPLATE.md).
3. **Explicit Version Bump:** Increment the relevant version identifier (`contract_version` in [module_contracts.json](./module_contracts.json), `data_version`, `network_version`, `session_revision`, or payload `version`) and keep deprecated fields/routes working across a compatibility window.
4. **Expand/Contract Database Migration:** Author a reversible Alembic migration in [apps/api/migrations/versions/](../../apps/api/migrations/versions) following [ADR-007](../adr/ADR-007-database-and-legacy-migration.md) (expand nullable column/table first, backfill safely, preserve legacy callers).

---

## 3. Running Independent 5-Module Mock Contract Tests

- **Backend 5-Module Suite (no live DB/providers required):**
  ```bash
  cd apps/api
  APP_ENV=test ROUTING_PROVIDER=mock pytest tests/test_cross_module_contracts.py tests/test_api_contract.py -v
  ```
- **TypeScript / Frontend 5-Module Suite (no backend required):**
  ```bash
  node packages/shared/scripts/test-module-contracts.mjs
  ```
