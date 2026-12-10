# ADR-007: Incremental Alembic Migration & Legacy Compatibility Bridge

- **Status:** Accepted (`2026-12-10`)
- **Task:** `M0-14`
- **Owners:** `M0` (DB Foundation), `M1` (Business Migrations), `M2`–`M5`

## Context & Rationale
`apps/api/migrations/` holds 30 verified Alembic revisions up to `0030_quote_channel_msg`. However, `M0-03` revealed that the local snapshot `apps/api/local_explorer.sqlite3` was left at revision `0024_itinerary_completion`, causing `users.operator_org_id` missing-column crashes until `alembic upgrade head` ran. Meanwhile, `M0-20` needs to add foundation frame tables (`poi_entrances`, `poi_footprints`, `itinerary_legs`, `h3_r9`, `stop_type`), and `M1` will own downstream business data migrations.

## Alternatives Considered
1. **Squash all 30 Alembic migrations into a fresh `0001_initial`:** Rejected — breaks existing PostgreSQL staging/dev databases already stamped with `0030_quote_channel_msg` and discards audit history.
2. **Allow every module `M1`–`M5` to mutate existing columns ad-hoc:** Rejected — creates conflicting Alembic heads and breaks legacy endpoints/tests.

## Decision
1. **Preserve Existing `0001`–`0030` Chain:** Never rewrite or delete existing revisions (`0001`..`0030`). All environments must run `alembic upgrade head` before startup (`M0-18`, `M0-19`).
2. **M0 Frame Migration (`M0-20`):** M0 adds additive, backward-compatible schema frames (`poi_entrances`, `poi_footprints`, `itinerary_legs`, nullable `h3_r9`, `stop_type` defaulting to `'experience_slot'`) with safe defaults so existing 766 tests and legacy endpoints continue passing.
3. **Module Migration Ownership:** `M1` owns POI/entrance/slot business data backfills and constraints; any schema change affecting `M2`–`M5` requires contract review (`M0-29`) and linear merge ordering (`BRANCHING.md`).

## Consequences & Impact
- **Positive:** Zero downtime on existing databases, clean linear Alembic history, and safe compatibility bridges for legacy callers.
- **Trade-off / Action:** Requires explicit migration smoke tests against a database copy (`M0-19`) and CI verification via `alembic history` / `alembic heads` (`M0-25`).
