# UrbanNexaAI — Deployment Guide

This document defines container, database, reverse-proxy, and static documentation deployment procedures for **UrbanNexaAI** (consolidating and updating [docs/operations.md](./operations.md)).

---

## 1. Environments

| Environment | Compose / Hosting | Database | Rate Limit & MFA | Payment Mode |
|---|---|---|---|---|
| **Development (`dev`)** | `docker-compose.yml` or local processes | SQLite or Docker PostGIS 16-3.4 | `RATE_LIMIT_ENABLED=false`, `ADMIN_MFA_REQUIRED=false` | Mock / Sandbox only |
| **Staging (`staging`)** | `docker-compose.prod.yml` + staging `.env` | PostgreSQL 16 + PostGIS 3.4 + Redis 7 | `RATE_LIMIT_ENABLED=true`, `ADMIN_MFA_REQUIRED=true` | VNPay/MoMo **Sandbox** (`HTTPS` Return/IPN) |
| **Production (`production`)** | `docker-compose.prod.yml` behind HTTPS TLS ingress | Managed/Dedicated PostgreSQL 16 + PostGIS + Redis 7 | `RATE_LIMIT_ENABLED=true`, `ADMIN_MFA_REQUIRED=true`, HSTS | Approved merchant credentials only (`M0-27`) |
| **Docs Portal (`docs-site`)** | GitHub Pages via `.github/workflows/deploy-pages.yml` | None (static SPA) | N/A | N/A |

---

## 2. Pre-Deployment Checklist

1. **Secrets & Keys Provisioned (Out-of-Band, Never Committed):**
   - `DATABASE_URL` (PostgreSQL + PostGIS), `REDIS_URL`
   - `AUTH_JWT_KEY_ID`, `AUTH_JWT_PRIVATE_KEY_B64` (and `AUTH_JWT_PUBLIC_KEYS_B64` during key rotation)
   - `INTEGRATION_SECRETS_KEY` (Fernet key; **back up separately from DB**)
   - `APP_SIGNING_SECRET`, `CORS_ORIGINS`, `WEB_APP_URL`, `PORTAL_APP_URL`
   - `TRUSTED_PROXY_IPS` set to exact ingress/reverse-proxy IP/CIDR
2. **Validate Compose Manifest:**
   ```bash
   docker compose -f docker-compose.prod.yml config
   ```
   Verify no wildcard `CORS_ORIGINS`, no default passwords, and required keys are injected.
3. **Run Secret Scan & CI Checks:**
   ```bash
   python scripts/secret_scan.py
   ```

---

## 3. Controlled Rollout Procedure

1. **Take Pre-Deploy Database Backup:**
   See [RUNBOOK.md](./RUNBOOK.md#2-backup--restore-postgresql).
2. **Build Images & Run One-Off Migration + RBAC Sync:**
   Never run two concurrent migration jobs.
   ```bash
   docker compose -f docker-compose.prod.yml build
   docker compose -f docker-compose.prod.yml run --rm --no-deps api alembic upgrade head
   docker compose -f docker-compose.prod.yml run --rm --no-deps api python -m scripts.sync_rbac
   ```
   Verify both commands exit `0` before updating traffic-serving containers.
3. **Start / Roll Services (`web`, `portal`, `api`, `worker`):**
   ```bash
   docker compose -f docker-compose.prod.yml up -d
   docker compose -f docker-compose.prod.yml ps
   ```
4. **Verify Health & Readiness:**
   ```powershell
   ./scripts/production-smoke.ps1 -BaseUrl https://api.urbannexa.ai
   ```
   Confirm `/health` (`200`), `/ready` (`200`), and `/api/ops/status` rejects unauthenticated calls (`401`/`403`).

---

## 4. GitHub Pages (`docs-site`) Deployment

1. In GitHub **Settings → Pages → Build and deployment**, set **Source: `GitHub Actions`**.
2. Pushes to `main` touching `docs-site/**` or `.github/workflows/deploy-pages.yml` automatically build `docs-site/dist/` (`base: './'`) and publish to `https://nguyentribaothang.github.io/UrbanNexaAI/`.

---

## 5. Rollback Overview

- **Application Container Rollback:** Re-deploy previous release Git tag (`git checkout <prev-tag>` / previous immutable container digest) and restart `api`, `worker`, `web`, `portal`.
- **Database Rollback:** Prefer forward-fix migrations or restore from the pre-deploy `.dump` archive via `scripts/restore-postgres.{ps1,sh}` after testing on an isolated target database. See [RUNBOOK.md](./RUNBOOK.md#3-rollback-procedure).
- **Security & Payment Sign-Off (`M0-27`):** Enforce environment templates (`.env.staging.example`, `.env.production.example`), TLS ingress (`deploy/nginx/urbannexa.https.conf`), `python scripts/check_deploy_safety.py --validate-templates`, and keep `PAYMENT_LIVE_APPROVED=false` until formal merchant sign-off. See [M0-27 Checklist](./baselines/M0-27-deployment-security-checklist.md).
