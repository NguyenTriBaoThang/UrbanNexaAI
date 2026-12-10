# UrbanNexaAI — Observability, Structured Logging & Retention Policy (`M0-28`)

Defines structured JSON logging, distributed trace ID propagation across `M0`–`M5`, `p95` / error-rate metrics, privacy-by-default PII scrubbing (GPS & prompt suppression), sample dashboard definitions, and retention limits.

---

## 1. Cross-Module Trace & Request ID Flow

1. **Client / Gateway (`packages/shared`):** [UrbanNexaApiClient](../packages/shared/src/client.ts) sends both `X-Request-ID` and `X-Trace-ID` on every API request and exposes them on `UrbanNexaApiError`.
2. **Backend Middleware ([main.py](../apps/api/app/main.py)):**
   - Extracts `X-Request-ID` (or assigns UUIDv4), extracts `X-Trace-ID` or W3C `traceparent` via [request_context.py](../apps/api/app/core/request_context.py), and resolves the owning architectural module (`M0`–`M5`) via `resolve_module_for_path` in [observability.py](../apps/api/app/core/observability.py).
   - Binds `current_request_id`, `current_trace_id`, and `current_module` to async `ContextVar`s and propagates `X-Request-ID` + `X-Trace-ID` on every HTTP response and `ErrorEnvelope`.
3. **Structured Logger ([logging.py](../apps/api/app/core/logging.py)):**
   - `RequestIdLogFilter` attaches `request_id`, `trace_id`, and `module_name` to every `urbannexa.*` log record so module logs (`M1` catalog, `M2` routing, `M3` chatbot, `M4` 3D GeoViz, `M5` planner/booking) correlate end-to-end under one `trace_id`.

---

## 2. Privacy-by-Default Rule (Zero Personal GPS & Prompt Logging)

With `OBSERVABILITY_DEBUG_SENSITIVE_LOGS=false` (default in every environment):

- **HTTP access logs** record ONLY bounded route templates (`sanitize_route_template`), `method`, `module`, `status`, `duration_ms`, `request_id`, `trace_id` — query strings, request bodies, collaboration invite tokens, GPS coordinates, and user chat prompts are **never** emitted.
- **`redact_sensitive_text` & `sanitize_log_payload`** automatically scrub:
  - Authorization Bearer tokens and `token=` / `key=` / `secret=` / `password=` query params → `[REDACTED]`
  - Personal coordinates (`lat`, `lon`, `lng`, `latitude`, `longitude`, `user_lat`, `user_lon`, `POINT(lon lat)`) → `[REDACTED_GPS]`
  - Prompt/query text keys (`prompt`, `raw_prompt`, `user_prompt`, `user_message`, `chat_message`, `raw_query`, `system_prompt`) → `[REDACTED_PROMPT]`

### Sample Structured Log Records

**HTTP Access Log (`urbannexa.request`):**
```json
{"timestamp":"2026-12-10T15:30:00.120000+00:00","level":"INFO","logger":"urbannexa.request","request_id":"req-9f1c2a","trace_id":"4bf92f3577b34da6a3ce929d0e0e4736","module":"M5","method":"POST","path":"/api/itineraries/preview","status":200,"duration_ms":38.42}
```

**Redacted Error / Diagnostic Log (`urbannexa.*`):**
```json
{"timestamp":"2026-12-10T15:30:01.045000+00:00","level":"WARNING","logger":"urbannexa.routing","request_id":"req-9f1c2a","trace_id":"4bf92f3577b34da6a3ce929d0e0e4736","module":"M2","message":"Upstream fallback on POINT([REDACTED_GPS]) prompt=[REDACTED_PROMPT] token=[REDACTED]"}
```

Inspect active privacy posture & sample redaction dynamically (requires `ops:read` / Admin MFA): `GET /api/ops/observability/sample`.

---

## 3. Latency (`p95`), Error Rate & Dashboard Endpoints

Protected by RBAC `P.OPS_READ` ([ops.py](../apps/api/app/api/routes/ops.py)):

- **`GET /api/ops/status`:** Worker heartbeat, notification outbox counts, plus live `telemetry` summary (`requests`, `p95_ms`, `server_error_rate`).
- **`GET /api/ops/metrics?window_seconds=900`:** Sliding-window JSON telemetry (`requests`, `errors_4xx`, `errors_5xx`, `server_error_rate`, `total_error_rate`, `latency_ms.{avg,p50,p95,p99,max}`, plus `by_module` across `M0`–`M5`).
- **`GET /api/ops/metrics/prometheus`:** Prometheus exposition format (`urbannexa_http_requests_total`, `urbannexa_http_errors_5xx_total`, `urbannexa_http_server_error_rate`, `urbannexa_http_request_duration_ms{quantile="0.50|0.95|0.99"}`, `urbannexa_module_p95_ms{module="M0..M5"}`).
- **Sample Grafana Dashboard:** [grafana-urbannexa-dashboard.json](observability/grafana-urbannexa-dashboard.json) (5 pre-configured SLO panels with alert thresholds: `p95 > 800 ms` critical, `5xx > 1%` critical).

---

## 4. Data & Telemetry Retention Policy

| Signal / Store | Retention Duration | PII Constraint | Config Setting / Owner |
|---|---|---|---|
| **Container JSON Logs** (`stdout` → aggregator) | **30 days** hot (`LOG_RETENTION_DAYS=30`) | Zero raw GPS, prompts, tokens, or invite IDs | `settings.log_retention_days` (DevOps) |
| **Aggregated Metrics** (`p50`/`p95`/`p99`, error ratios) | **90 days** (`METRICS_RETENTION_DAYS=90`) | Aggregate counters & quantiles only | `settings.metrics_retention_days` (DevOps) |
| **Trace Correlation Metadata** (`trace_id`, `request_id`, `module`) | **14 days** | Route template & timing metadata only | Log/trace backend TTL |
| **Security & Admin Audit Logs** (`audit_logs`, `auth_events`) | **365 days** (`AUDIT_LOG_RETENTION_DAYS=365`) | Masked secrets, actor ID + action trail | `settings.audit_log_retention_days` (SecOps) |
| **Raw Personal GPS / Raw Chat Prompts in Logs** | **0 days** (suppressed by default) | Disabled unless temporary `OBSERVABILITY_DEBUG_SENSITIVE_LOGS=true` audit override | `settings.observability_debug_sensitive_logs` |
