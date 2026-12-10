# ADR-001: Keep Existing Monorepo Stack

- **Status:** Accepted (`2026-12-10`)
- **Task:** `M0-14`
- **Owners:** `M0` (All Modules `M1`–`M5`)

## Context & Rationale
The inherited `LocalExplorerAI` repository already delivers working, tested applications across `apps/api` (FastAPI + SQLAlchemy 2.0 + Alembic with 30 revisions and 766 passing tests), `apps/web` (React 18.3 + TypeScript + Vite 6 + Three.js + Leaflet with 18 passing tests), `apps/portal` (React 18.3 + Tailwind), and `docs-site` (Vite static docs). Rewriting into a different stack (e.g., Next.js/NestJS/Django) during M0 would discard existing auth/RBAC, 3D WebGL, booking holds, and test coverage, delaying `M1`–`M5`.

## Alternatives Considered
1. **Rewrite frontend/backend into Next.js full-stack or microservices:** Rejected — introduces high migration risk, duplicates auth/RBAC/Alembic work, and breaks existing test suites.
2. **Split `apps/` into separate Git repositories per module:** Rejected — increases contract drift and prevents atomic schema + UI PRs across `M1`–`M5`.

## Decision
Retain the existing monorepo layout (`apps/api`, `apps/web`, `apps/portal`, `docs-site`) and stack:
- **Backend:** Python 3.12/3.13, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PostgreSQL 16 + PostGIS 3.4 (SQLite in unit/integration tests), Redis 7.
- **Frontends:** React 18.3, TypeScript 5.6, Vite 6, Tailwind CSS, Three.js, Leaflet / Goong JS.

## Consequences & Impact
- **Positive:** Preserves all 766 backend tests and 18 web tests; enables `M1`–`M5` to start immediately inside well-defined module boundaries.
- **Trade-off / Action:** Requires fixing legacy `.env` / SQLite path discrepancies (`M0-18`) and introducing Vite chunk splitting in `apps/web` & `apps/portal` (`M0-23`).
