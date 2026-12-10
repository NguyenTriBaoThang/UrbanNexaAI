# M0-27 Deployment Security Checklist & Rollback Verification

- **Task:** `M0-27` (`P0`) — An toàn triển khai
- **Requirement:** Tách `dev`/`staging`/`prod`, HTTPS, cấu hình domain/CORS, backup, secret scan, dependency scan; thanh toán chỉ sandbox khi chưa duyệt; có checklist bảo mật, rollback và không commit khóa.
- **Verification Date:** `2026-12-10`

---

## 1. Environment Separation (`dev` / `staging` / `prod`)

| Control | Development (`dev`) | Staging (`staging`) | Production (`production`) |
|---|---|---|---|
| **Env Template** | [.env.example](../../.env.example) | [.env.staging.example](../../.env.staging.example) | [.env.production.example](../../.env.production.example) |
| **Compose Definition** | [docker-compose.yml](../../docker-compose.yml) | [docker-compose.staging.yml](../../docker-compose.staging.yml) | [docker-compose.prod.yml](../../docker-compose.prod.yml) |
| **Primary Database** | Local SQLite or dev Postgres | Isolated `urbannexa_staging` PostGIS (`ssl`/private network) | Managed `urbannexa_prod` PostGIS (`postgres` default password blocked) |
| **Rate Limit (`Redis`)** | `false` default | Enforced `true` (`urbannexa:staging:rl`) | Enforced `true` (`urbannexa:prod:rl`) |
| **Admin MFA (`TOTP`)** | Optional in dev | Enforced `true` (`ADMIN_MFA_REQUIRED=true`) | Enforced `true` (`ADMIN_MFA_REQUIRED=true`) |
| **Legacy Provider Key** | Allowed in dev (`true`) | Disabled (`ALLOW_PROVIDER_ACCESS_KEY=false`) | Disabled (`ALLOW_PROVIDER_ACCESS_KEY=false`) |
| **Auth Cookie Mode** | Plain HTTP (`le_at`/`le_rt`) | `Secure` + `__Host-le_at` / `__Secure-le_rt` | `Secure` + `__Host-le_at` / `__Secure-le_rt` |
| **Payment Gateways** | Sandbox only | **Sandbox locked** (`PAYMENT_LIVE_APPROVED=false`) | **Sandbox until approved** (`PAYMENT_LIVE_APPROVED=false` default) |

Runtime enforcement lives in [config.py](../../apps/api/app/core/config.py) (`normalized_app_env`, `is_staging_or_prod`, `validate_deployment_security`), [momo.py](../../apps/api/app/services/momo.py), and [main.py](../../apps/api/app/main.py).

---

## 2. Pre-Deployment Security & Domain/HTTPS Sign-Off Checklist

Complete and check off **all items** before promoting a release to `staging` or `production`:

- [x] **No Keys Committed (`Secret Hygiene`):** Verified via [secret_scan.py](../../scripts/secret_scan.py) (`1,160` tracked files, `0` unignored sensitive files, `0` secret matches); `.env`, `.env.*` (except `*.example`), `*.sqlite*`, `*.key`, `*.pem`, `.local-secrets/` remain gitignored in [.gitignore](../../.gitignore).
- [x] **Automated Env & Compose Safety Gate:** [check_deploy_safety.py](../../scripts/check_deploy_safety.py) (`--validate-templates` & `--env-file`) verifies Postgres non-SQLite DB, non-default prod DB password, RS256 & Fernet keys, MFA & rate-limiting enabled, and sandbox payment defaults across compose manifests.
- [x] **HTTPS Termination & Trusted Proxy:** Reference ingress [urbannexa.https.conf](../../deploy/nginx/urbannexa.https.conf) redirects HTTP → HTTPS (`301`), enforces TLSv1.2/1.3, injects `X-Forwarded-Proto https`, sets `Strict-Transport-Security: max-age=31536000; includeSubDomains` (enforced by API in `staging` & `production`), and keeps `proxy_buffering off` for AI chat SSE streams.
- [x] **Domain & CORS Allowlist:** Wildcard `CORS_ORIGINS=*` is rejected in `staging`/`production` at config load (`validate_cors_origins_safety`); `WEB_APP_URL`, `PORTAL_APP_URL`, and `CORS_ORIGINS` must name explicit public `https://` domains (`urbannexa.ai` / `portal.urbannexa.ai`).
- [x] **Payment Sandbox Lock (`PAYMENT_LIVE_APPROVED`):** Both `vnpay_checkout_enabled` and `MomoConfig.checkout_enabled` return `False` if environment is `"production"` while `PAYMENT_LIVE_APPROVED=false`. `docker-compose.staging.yml` and `docker-compose.prod.yml` default both gateways to `sandbox` and `PAYMENT_LIVE_APPROVED=false`. `GET /api/payments/status` exposes `payment_live_approved`.
- [x] **Dependency Vulnerability Scanning:** Configured weekly + PR automated scanning in [.github/workflows/security.yml](../../.github/workflows/security.yml) (`pip-audit -r apps/api/requirements.txt` and `npm audit --omit=dev --audit-level=high` across `apps/web`, `apps/portal`, `docs-site`) and automated updates via [.github/dependabot.yml](../../.github/dependabot.yml).
- [x] **Encrypted Off-Host Key & PostgreSQL Backup Plan:** Pre-deploy `pg_dump` custom archive (`scripts/backup-postgres.{ps1,sh}`) paired with separate out-of-band backup of `INTEGRATION_SECRETS_KEY`, `AUTH_JWT_PRIVATE_KEY_B64`, and `APP_SIGNING_SECRET`.

---

## 3. Rollback & Emergency Payment Kill-Switch Runbook

Full procedures reside in [RUNBOOK.md](../RUNBOOK.md#4-rollback-procedure) and [DEPLOYMENT.md](../DEPLOYMENT.md#5-rollback-overview). Quick operator actions:

1. **Immediate Live Payment Freeze (Zero Code Redeploy):**
   - Set `PAYMENT_LIVE_APPROVED=false` (and `VNPAY_ENVIRONMENT=sandbox` / `MOMO_ENVIRONMENT=sandbox`) in deployment secret config and restart `api`.
   - Both checkout endpoints immediately reject new live gateway sessions while preserving `/api/payments/vnpay/ipn` & reconciliation history inspection.
2. **Application Code Rollback:**
   - Never force-push `main`. Revert merge commits cleanly on a `hotfix/*` branch (`git revert -m 1 <merge_sha>`) or redeploy previous immutable container digest/Git tag and verify via [production-smoke.ps1](../../scripts/production-smoke.ps1).
3. **Database Schema Rollback:**
   - Stop `api` + `worker`, keep backward-compatible schema when downgrading app container (`ADR-007`), or restore verified pre-deploy `.dump` archive via [restore-postgres.sh](../../scripts/restore-postgres.sh) / [restore-postgres.ps1](../../scripts/restore-postgres.ps1) into an isolated DB first.

---

## 4. Verification Summary (`M0-27`)

- **Security & Payment Regression Tests:** [test_deployment_security.py](../../apps/api/tests/test_deployment_security.py) + security, MFA, booking, MoMo, quote-link, hardening, and integration suites (`APP_ENV=test ROUTING_PROVIDER=mock`).
- **Automated Hygiene Gates:** [secret_scan.py](../../scripts/secret_scan.py), [check_deploy_safety.py](../../scripts/check_deploy_safety.py) (`--validate-templates`), YAML validation, Ruff lint & format checks across all M0 modules.
