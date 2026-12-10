# ADR-006: Shared Frontend Selection Store & Dual App Shell Preservation

- **Status:** Accepted (`2026-12-10`)
- **Task:** `M0-14`
- **Owners:** `M0` (Frontend Shell), `M3`, `M4`, `M5`

## Context & Rationale
`apps/web` (Traveler SPA) and `apps/portal` (Partner, Operator & Admin Portal) currently manage local page state independently (e.g., `journey.tsx` in `apps/web` vs separate page hooks). As `M1`–`M5` add new views (Admin H3 QA, 3D Landmark selection, AI Concierge itinerary versions, Planner leg inspection), components across `/explore`, `/chat`, `/planner`, `/itinerary/:id`, and `/map-3d` must stay synchronized without breaking existing routes or URLs.

## Alternatives Considered
1. **Merge `apps/web` and `apps/portal` into one bundle:** Rejected — mixes heavy Three.js/GLB traveler UI with B2B/Admin RBAC screens, increasing bundle bloat and security surface.
2. **Adopt Redux Toolkit / heavy external state framework across all legacy pages immediately:** Rejected — unnecessary rewrite of working pages prior to test coverage (`M0-17`).

## Decision
1. **Keep Dual Frontends & Existing Routes:** Preserve `apps/web` (`:8080`) and `apps/portal` (`:8081`) and all legacy routes (`/`, `/explore`, `/places`, `/chat`, `/planner`, `/itinerary/:id`, `/map-3d`, `/partner`, `/operator`, `/admin`).
2. **Shared Typed Selection Store (`M0-24`):** Introduce a lightweight typed store synchronizing `selectedPOI`, `selectedEntrance`, `selectedPlan`, `planVersion`, and `selectedLeg` across map, 3D viewer, timeline, and chat panels.
3. **Redesigned Tourism + GeoAI Theme Shell (`M0-23`):** Standardize design tokens, typography, responsive layout, shared `Button`/`Modal`/`Card`/`MapShell` primitives, and `M1`–`M5` placeholder views.

## Consequences & Impact
- **Positive:** Enables `M3`, `M4`, and `M5` UI tracks to integrate against one shared selection state while preserving every existing user/staff route.
- **Trade-off / Action:** Legacy `journey.tsx` storage keys (`local-explorer:journey:v1:*`) should be read-compatible during migration to `urbannexa:*`.
