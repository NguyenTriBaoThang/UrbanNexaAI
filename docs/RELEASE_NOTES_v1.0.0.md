# UrbanNexaAI v1.0.0 — Release Notes (Candidate & P0 Gate)

> **Status:** **M0 P0 (`foundation-ready`, tag on `c52c5c8`) Verified · Release Acceptance Harness (`M0-32`) Executed.**  
> Cut final Git tag `v1.0.0` once feature tracks `M1`–`M5` complete their post-M0 implementation PRs and re-run `.github/workflows/release.yml`.

---

## Highlights & Delivered Capabilities

### 1. Unified GeoAI Architecture & Branding (`UrbanNexaAI`)
- Transitioned repository identity, packages (`urbannexa-ai-*`), OpenAPI specification (`230` paths · `269` operations · `146` schemas), Traveler Web (`apps/web`), Partner/Admin Portal (`apps/portal`), and static documentation portal (`docs-site`).
- Rebuilt home & module hubs with Tourism + AI aesthetics, logo/banner/pipeline diagrams, shared `@urbannexa/shared` reactive state (`selectedPOIId`, `selectedEntranceId`, `selectedPlanId`, `planVersion`, `selectedLegId`), and Page 7 District 1 Pilot fixtures.

### 2. Data, Spatial & Schema Foundation (`0031_m0_frame_schema`)
- Enforced WGS84 (`SRID 4326`) spatial geometry + PostGIS `::geography` distance computations and `Asia/Ho_Chi_Minh` timezone consistency.
- Added frame schema tables (`poi_entrances`, `poi_footprints`, `itinerary_legs`) and versioning columns (`stable_key`, `h3_r9`, `data_version`, `network_version`) while maintaining 100% legacy compatibility.

### 3. Security, Deployment Separation & Payment Safety (`M0-27`)
- Separated `development`, `staging` ([docker-compose.staging.yml](../docker-compose.staging.yml), [.env.staging.example](../.env.staging.example)), and `production` ([docker-compose.prod.yml](../docker-compose.prod.yml), [.env.production.example](../.env.production.example)) with mandatory MFA & Redis rate limiting in staging/prod.
- Added Nginx TLS/HSTS ingress reference ([deploy/nginx/urbannexa.https.conf](../deploy/nginx/urbannexa.https.conf)), Git secret scanning ([scripts/secret_scan.py](../scripts/secret_scan.py)), deployment posture validation ([scripts/check_deploy_safety.py](../scripts/check_deploy_safety.py)), and weekly `pip-audit` + `npm audit` CI scanning ([.github/workflows/security.yml](../.github/workflows/security.yml)).
- Enforced `PAYMENT_LIVE_APPROVED=false` fail-closed payment lock so VNPay and MoMo stay strictly in `sandbox` until formal release sign-off.

### 4. Observability, Contracts & Continuous Integration (`M0-28` – `M0-30`)
- Added end-to-end `X-Trace-ID` / `X-Request-ID` propagation across modules `M0`–`M5`, PII-safe JSON log scrubbing (suppressing personal GPS & prompt text by default), `/api/ops/metrics` (`p50`/`p95`/`p99` & error rate), Prometheus scrape endpoint, and Grafana SLO dashboard ([docs/observability/grafana-urbannexa-dashboard.json](./observability/grafana-urbannexa-dashboard.json)).
- Locked `M1`–`M5` module owners, fixtures, and 4 breaking-change gates (`ADR + @CODEOWNERS review + version bump + expand/contract migration`) with independent 5-module mock suites.
- Added centralized feature flags ([feature_flags.py](../apps/api/app/core/feature_flags.py)), idempotent shared staging seeding ([seed_staging_shared.py](../apps/api/scripts/seed_staging_shared.py)), and standalone end-to-end demo runner ([run_milestone_demo.py](../scripts/run_milestone_demo.py)).

---

## Upgrade & Rollback Summary
- **Deploy / Upgrade:** Back up PostgreSQL via `scripts/backup-postgres.{ps1,sh}`, run `alembic upgrade head` (`0031_m0_frame_schema`), `python -m scripts.sync_rbac`, and verify `/ready` + `scripts/production-smoke.ps1`.
- **Instant Rollback & Kill Switches:** Set `PAYMENT_LIVE_APPROVED=false` (freeze live gateway charges), `ENABLE_BOOTSTRAP_RANKER=false` (revert ranking to deterministic `rule-baseline-v1`), `FEATURE_*=false` (disable unstable experimental submodules), or restore verified pre-deploy `.dump` via `scripts/restore-postgres.{ps1,sh}` ([RUNBOOK.md](./RUNBOOK.md)).
