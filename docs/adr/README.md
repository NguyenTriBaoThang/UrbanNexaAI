# UrbanNexaAI — Architecture Decision Records (ADR)

Index of architectural decisions established during **Work Package M0** (`M0-14`). Breaking changes to cross-module contracts (`M1`–`M5`) require a new or superseding ADR reviewed by affected module leads.

| ID | Title | Status | Scope / Owners |
|---|---|---|---|
| [ADR-001](./ADR-001-keep-existing-stack.md) | Keep Existing Monorepo Stack (FastAPI, PostGIS, React/Vite/Three.js) | Accepted | `M0`–`M5` |
| [ADR-002](./ADR-002-poi-identity-and-stop-slots.md) | Stable POI Identity, Entrance ID & Stop-Type Conditional Slot Nullability | Accepted | `M0`, `M1`, `M5` |
| [ADR-003](./ADR-003-h3-resolution-9-spatial-index.md) | Spatial Indexing with H3 Resolution 9 alongside PostGIS SRID 4326 | Accepted | `M1`, `M2`, `M4` |
| [ADR-004](./ADR-004-router-abstraction.md) | Routing Provider Abstraction (`RouteRequest` / `MatrixResult` in meters & seconds) | Accepted | `M2`, `M5` |
| [ADR-005](./ADR-005-shared-feasibility-gate.md) | Shared Deterministic Feasibility Gate Preceding AI/ML Ranking | Accepted | `M3`, `M5` |
| [ADR-006](./ADR-006-shared-ui-state-and-shells.md) | Shared Frontend Selection Store & Dual App Shell Preservation | Accepted | `M0`, `M3`, `M4`, `M5` |
| [ADR-007](./ADR-007-database-and-legacy-migration.md) | Incremental Alembic Migration & Legacy Compatibility Bridge | Accepted | `M0`, `M1`–`M5` |
