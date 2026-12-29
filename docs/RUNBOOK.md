# UrbanNexaAI — Operations & Incident Runbook

Reference procedures for health checks, troubleshooting common errors, PostgreSQL backup/restore, break-glass admin recovery, and deployment rollbacks.

---

## 1. Health & Diagnostics Endpoints

| Endpoint | Auth | Purpose | Expected Healthy Output |
|---|---|---|---|
| `GET /health` | Public | Process liveness | `200 {"status": "ok"}` |
| `GET /ready` | Public | DB + Redis readiness | `200 {"status": "ready", "database": "ok", ...}` |
| `GET /api/ops/status` | Admin / `ops:read` service key | Outbox counts, Redis worker heartbeat, active events, telemetry summary | `200` with `notifications`, `worker`, `telemetry` |
| `GET /api/ops/metrics` | Admin / `ops:read` | Sliding-window `p50`/`p95`/`p99` latencies, error rates, `M0`–`M5` breakdown | `200` telemetry JSON |
| `GET /api/ops/metrics/prometheus` | Admin / `ops:read` | Prometheus scrape metrics (`urbannexa_http_*`, `urbannexa_module_p95_ms`) | `200` `text/plain` |
| `GET /api/ops/observability/sample` | Admin / `ops:read` | Redacted sample log & active retention/privacy policy | `200` sample & policy |
| `GET /api/ops/jobs` | Admin / `ops:read` | `OpsJobRun` worker history | `200` list |
| `GET /api/payments/status` | Public | Active payment provider & readiness flag | `200` (`checkout_enabled`, `environment`) |
| `GET /api/chat/status` | Public | LLM / offline fallback availability | `200` (`assistant_mode`) |

> **Incident Tracing & Privacy:** Capture `X-Request-ID` / `X-Trace-ID` headers and filter container JSON logs by `trace_id`. Raw personal GPS and user prompts are masked by default ([OBSERVABILITY.md](./OBSERVABILITY.md)).

---

## 2. Common Error Triage

| Symptom / Code | Probable Cause | Resolution |
|---|---|---|
| `sqlite3.OperationalError: no such column: users.operator_org_id` | Local DB is behind Alembic head (`0024` vs `0030`) | Run `cd apps/api && alembic upgrade head` |
| `503 RATE_LIMIT_STORE_UNAVAILABLE` | `RATE_LIMIT_ENABLED=true` and Redis is unreachable | Restore Redis container/network; check `REDIS_URL` |
| `429 RATE_LIMITED` | Client exceeded `auth`/`chat`/`costly`/`general` per-minute quota | Honor `Retry-After: 60`; verify `TRUSTED_PROXY_IPS` so proxy IP is not treated as a single client |
| `429 CONTRIBUTION_LIMIT` | One address sent more than 10 places to `POST /api/poi-contributions` within an hour | Wait up to an hour; if unrelated visitors are refused together, verify `TRUSTED_PROXY_IPS` |
| `503 INTEGRATION_SECRETS_NOT_CONFIGURED` | `INTEGRATION_SECRETS_KEY` missing or rotated without re-encryption | Set valid Fernet `INTEGRATION_SECRETS_KEY` in `.env` / secret store |
| `503 ROUTING_NOT_CONFIGURED` | `ROUTING_PROVIDER=goong` without `GOONG_API_KEY` | Configure `GOONG_API_KEY` in Portal Integrations / `.env`, or set `ROUTING_PROVIDER=mock` in dev |
| `503 LLM_NOT_CONFIGURED` | Missing `OPENAI_API_KEY` / `GEMINI_API_KEY` and `LLM_FALLBACK_ENABLED=false` | Configure LLM key or enable `LLM_FALLBACK_ENABLED=true` for offline parser |
| `503 PAYMENT_GATEWAY_NOT_CONFIGURED` | Missing VNPay/MoMo merchant credentials or non-HTTPS Return/IPN URL | Configure valid sandbox/prod merchant credentials and public HTTPS Return/IPN URLs |
| `409 SLOT_UNAVAILABLE` / `STALE_VERSION` | Concurrent seat hold or stale itinerary version | Refresh itinerary/slot state and retry with latest `version` |
| `apps/api` `pytest` hangs on Windows sandbox | `starlette.testclient.TestClient` needs loopback socket access | Run `pytest -p no:cacheprovider -q` in a normal shell with `APP_ENV=test` |

---

## 3. Backup & Restore (PostgreSQL)

### Backup
Provide `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, and `PGPASSWORD` via environment/secret manager (never CLI flags):
```powershell
# Windows PowerShell
./scripts/backup-postgres.ps1 -OutputDirectory G:\Backups\UrbanNexaAI
```
```bash
# Linux / Container host
bash scripts/backup-postgres.sh /var/backups/urbannexa
```

### Restore (Always Test on Isolated DB First)
```powershell
./scripts/restore-postgres.ps1 -BackupFile <path-to.dump> -TargetDatabase urbannexa_restore_test
```
```bash
bash scripts/restore-postgres.sh <path-to.dump> urbannexa_restore_test
```
> Store dumps in encrypted off-host storage. Backup scripts cover PostgreSQL logical data only (back up `INTEGRATION_SECRETS_KEY`, `AUTH_JWT_PRIVATE_KEY_B64`, and media/LFS assets separately).

---

## 4. Rollback Procedure

1. **Git / Release Artifact Rollback (Never Force-Push `main`):**
   - Revert bad merge commit cleanly on a `hotfix/*` branch via PR:
     ```bash
     git checkout -b hotfix/revert-<pr> main
     git revert -m 1 <merge_commit_sha>
     ```
   - Or redeploy the previous known-good release tag/image digest.
2. **Database Schema Rollback:**
   - **Preferred:** Roll back application code only if the migration was backward-compatible (`ADR-007`).
   - **If schema downgrade is unavoidable:**
     1. Stop `api` and `worker` containers (`docker compose -f docker-compose.prod.yml stop api worker`).
     2. Either execute targeted `alembic downgrade <prev_rev>` after verifying no destructive data loss, OR restore the pre-deploy `.dump` archive into a clean target DB (`restore-postgres`) and point `DATABASE_URL` to the verified restore.
     3. Verify `GET /ready` and run `./scripts/production-smoke.ps1`.
3. **ML Model Rollback (`MODEL_VERSIONING.md`):**
   - Set `ENABLE_BOOTSTRAP_RANKER=false` to immediately revert experience ranking to deterministic `rule-baseline-v1` with zero restart downtime beyond env reload.

---

## 5. Break-Glass Admin Recovery & Outbox Worker

- **Reset Admin Password or Lost TOTP Device** (logged to `auth_events`):
  ```powershell
  cd apps/api
  python -m scripts.admin_recovery set-password --email <admin-email>
  python -m scripts.admin_recovery reset-mfa --email <admin-email>
  ```
- **Worker Recovery:** `scripts/worker.py` automatically recovers rows stuck in `sending` older than 5 minutes (`locked_at < now - 5m`) back to `retry`.
