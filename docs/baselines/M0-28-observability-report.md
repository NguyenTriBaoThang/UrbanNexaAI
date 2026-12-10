# M0-28 Observability Implementation & Verification Report

- **Task:** `M0-28` (`P0`) — Quan sát hệ thống
- **Requirement:** Thiết kế log có cấu trúc, metrics `p95` / error rate, trace ID qua module; không log GPS cá nhân hoặc prompt nhạy cảm mặc định; dashboard/log mẫu và chính sách retention.
- **Verification Date:** `2026-12-10`

---

## 1. Delivered Components

| Capability | Implementation / Artifact | Details |
|---|---|---|
| **Cross-Module Trace Context** | [request_context.py](../../apps/api/app/core/request_context.py), [main.py](../../apps/api/app/main.py), [errors.py](../../apps/api/app/core/errors.py) | Extracts `X-Trace-ID` / W3C `traceparent`, attributes owning module (`M0`–`M5`), propagates `X-Trace-ID` & `X-Request-ID` across responses/errors and CORS headers |
| **Shared Client Tracing** | [client.ts](../../packages/shared/src/client.ts) | Auto-generates & forwards `X-Trace-ID` + `X-Request-ID`, exposes both on `UrbanNexaApiError` |
| **Structured JSON Logs & PII Scrubbing** | [logging.py](../../apps/api/app/core/logging.py), [config.py](../../apps/api/app/core/config.py) | Single-line JSON (`request_id`, `trace_id`, `module`, `level`, `message`); `OBSERVABILITY_DEBUG_SENSITIVE_LOGS=false` redacts GPS (`[REDACTED_GPS]`), prompts (`[REDACTED_PROMPT]`), and tokens (`[REDACTED]`) |
| **`p95` Latency & Error Rate Telemetry** | [observability.py](../../apps/api/app/core/observability.py), [ops.py](../../apps/api/app/api/routes/ops.py) | Thread-safe bounded `MetricsRegistry` exposing `GET /api/ops/metrics`, `GET /api/ops/metrics/prometheus`, `GET /api/ops/observability/sample`, and `/api/ops/status.telemetry` under `P.OPS_READ` |
| **Dashboard, Sample Logs & Retention Policy** | [OBSERVABILITY.md](../OBSERVABILITY.md), [grafana-urbannexa-dashboard.json](../observability/grafana-urbannexa-dashboard.json), [RUNBOOK.md](../RUNBOOK.md) | 5-panel Grafana SLO dashboard (`p50`/`p95`/`p99`, `5xx` error ratio, M0–M5 breakdown), redacted log samples, retention schedule (`30d` logs / `90d` metrics / `14d` traces / `365d` audit / `0d` raw GPS/prompts) |
| **OpenAPI & Contract Sync** | [openapi.json](../openapi.json), [API_CONTRACT.md](../API_CONTRACT.md) | Synchronized `229` paths (`268` operations, `146` schemas) |

---

## 2. Verification Scope (`M0-28`)

- **Backend Observability, Contract, Operations, RBAC & Boundaries (`pytest` on 6 suites):** [test_observability.py](../../apps/api/tests/test_observability.py), [test_backend_foundation.py](../../apps/api/tests/test_backend_foundation.py), [test_operations.py](../../apps/api/tests/test_operations.py), [test_rbac.py](../../apps/api/tests/test_rbac.py), [test_module_boundaries.py](../../apps/api/tests/test_module_boundaries.py), [test_api_contract.py](../../apps/api/tests/test_api_contract.py)
- **Shared Client & Contracts:** `tsc -p packages/shared/tsconfig.json --noEmit`, `node packages/shared/scripts/test-client.mjs`, `node packages/shared/scripts/test-store-mocks.mjs`
- **Code Hygiene & CI Alignment:** [secret_scan.py](../../scripts/secret_scan.py), Ruff repo check (`app/ tests/`), strict `ruff check --select E,F,I,B` & `ruff format --check` across all `22` M0 Python files.
