# UrbanNexaAI — API Contract & Standards

| Field | Value |
|---|---|
| **Contract Version** | `1.0.0-m0` (API OpenAPI `0.1.0`) |
| **OpenAPI Snapshot** | [docs/openapi.json](./openapi.json) (314 paths · 360 operations · 276 schemas) |
| **Interactive Swagger** | `GET /docs` · `GET /openapi.json` |
| **Base URLs** | Local: `http://localhost:8000` · Target Prod: `https://api.urbannexa.ai` |
| **Contract Fixtures, Governance & Mock** | [docs/contracts/module_contracts.json](./contracts/module_contracts.json) · [GOVERNANCE.md](./contracts/GOVERNANCE.md) · [m0_contracts.json](./contracts/fixtures/m0_contracts.json) · `scripts/mock_api_server.py` |

---

## 1. JSON, Unit & Naming Conventions

1. **Media Type & Encoding:** `application/json; charset=utf-8` (streaming chat/trips uses `text/event-stream`).
2. **Timestamps & Timezone:** ISO 8601 offset-aware strings (`2026-12-15T09:00:00+07:00` or UTC `Z`), canonical zone `Asia/Ho_Chi_Minh`.
3. **Monetary Amounts:** Integer VND (`amount_vnd`, `budget_vnd`, `price_vnd`, `estimated_cost_vnd`), never floating-point currency.
4. **Geospatial & Routing Units:**
   - Coordinates: WGS84 (`SRID 4326`), `latitude` (`-90..90`), `longitude` (`-180..180`); GeoJSON coordinates `[longitude, latitude]`.
   - M2-02 uses nonnegative integers for **`distance_m`** (metres) and **`duration_sec`** (seconds). Both are null for failed legs. Frozen M0 fixtures retain `duration_s`. See the [routing contract](./baselines/M2-02-routing-contract.md) and [JSON Schema](./contracts/m2_routing.schema.json).
   - Spatial cell index (`M1` target): H3 Resolution 9 hex string (`h3_r9`, e.g., `8965b566a3fffff`).
5. **Identifiers:** String UUIDs or deterministic slug IDs (`poi_id`, `entrance_id`, `slot_id`, `itinerary_id`).

---

## 2. Correlation (`X-Request-ID`), Versioning & Rate Limits

### 2.1 `X-Request-ID` & `X-Trace-ID`
- Clients may send `X-Request-ID` matching `^[A-Za-z0-9._:-]{1,96}$`, plus `X-Trace-ID` (or W3C `traceparent`) for cross-module `M0`–`M5` tracing ([OBSERVABILITY.md](./OBSERVABILITY.md)).
- If omitted or invalid, FastAPI generates a UUIDv4 / fallback trace ID.
- Every response (including `4xx`/`5xx` and rate-limit responses) returns `X-Request-ID` and `X-Trace-ID` headers and embeds `request_id` inside `error`.

### 2.2 Versioning & Compatibility Policy
- **Route Prefix:** Existing `/api/*` endpoints remain mounted and **backward-compatible** throughout `M1`–`M5`.
- **Payload & Optimistic Versioning:**
  - Mutable plans/slots use integer `version` / `current_version` for optimistic concurrency (`409` on stale update).
  - Cross-module `M1`–`M5` payloads include `data_version`, `network_version`, or `session_revision` where applicable.
  - Breaking contract changes require **all 4 gates** ([GOVERNANCE.md](./contracts/GOVERNANCE.md)): an ADR (`M0-14`), affected `@CODEOWNERS` review, explicit version bump (`contract_version` / `data_version` / `network_version`), and expand/contract migration (`ADR-007`).

### 2.3 Rate-Limit Headers
When `RATE_LIMIT_ENABLED=true`, responses include:
- `X-RateLimit-Remaining`: remaining requests in the current 60-second window.
- On `429 RATE_LIMITED`: `Retry-After: 60`.

---

## 3. Standard Error Envelope

All `4xx` and `5xx` application errors follow `error_response()` in `apps/api/app/main.py`:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed.",
    "details": [
      { "field": "body.start_at", "message": "Field required" }
    ],
    "request_id": "56ce5c11-c9f3-4db7-88a7-6ca46c6469be"
  }
}
```

### Standard Error Codes

| HTTP | Code | Meaning |
|---|---|---|
| `400` | `HTTP_ERROR` / domain error | Malformed business state or invalid signature/amount |
| `401` | `AUTH_REQUIRED` / `INVALID_TOKEN` | Missing, expired, or revoked RS256 access token |
| `403` | `ROLE_FORBIDDEN` / `PROVIDER_PROFILE_REQUIRED` / `CSRF_ORIGIN_MISMATCH` | Authenticated actor lacks permission, active profile, or valid origin |
| `404` | `HTTP_ERROR` | Resource does not exist or is outside caller scope |
| `409` | `SLOT_UNAVAILABLE` / `STALE_VERSION` / `PAYMENT_ATTEMPT_IN_PROGRESS` | Optimistic concurrency or capacity conflict |
| `422` | `VALIDATION_ERROR` | Pydantic schema validation failure (`details[]` populated) |
| `429` | `RATE_LIMITED` | Client exceeded per-minute rate bucket (`auth`, `chat`, `costly`, `general`) |
| `502` | `LLM_PROVIDER_ERROR` / `PAYMENT_PROVIDER_ERROR` | Upstream external provider error |
| `503` | `LLM_NOT_CONFIGURED` / `ROUTING_NOT_CONFIGURED` / `PAYMENT_GATEWAY_NOT_CONFIGURED` | Optional external integration unconfigured |
| `503` | `ROUTING_QUOTA_EXCEEDED` / `GEOCODING_QUOTA_EXCEEDED` | Upstream quota pause. Check `Retry-After`. |
| `504` | `ROUTING_TIMEOUT` / `GEOCODING_TIMEOUT` | The upstream service timed out. |

The single-leg endpoint `POST /api/routing/route` returns HTTP 200 with `status`, `reason_code` and optional `retry_after_sec` for provider failures. Successful Goong routes include `attribution` and a public `source_uri`. The legacy `/routing/road` endpoint retains HTTP 503 on routing failure. See the [Goong adapter and error mapping](./baselines/M2-03-goong-adapter.md).

When the [Valhalla walking pilot](./baselines/M2-04-valhalla-walking.md) is ready, `GET /api/routing/capabilities` includes `walking` in `supported_modes` and returns a non-null `walking_network_version`. Send that value as `network_version` with `mode=walking` to `POST /api/routing/route`. Successful walks use `source=valhalla_pedestrian`. A disconnected entrance yields `unreachable / NO_ROUTE`. Endpoints outside the extract yield `unavailable / OUTSIDE_PILOT`. Both failures have null metrics and geometry.

---

## 4. Pagination Standards

1. **Legacy Compatibility Endpoints:** Existing public catalog routes (e.g., `GET /api/pois`, `GET /api/experiences`) return JSON arrays with optional query filtering (`limit`, `offset` where supported). Legacy response shapes must not be broken during `M1`–`M5`.
2. **Paged Endpoints & New `M1`–`M5` Contracts:** Accept `limit` (default `20`, max `100`) and `offset` (`>= 0`) or `cursor`, returning:
   ```json
   {
     "items": [],
     "total": 0,
     "limit": 20,
     "offset": 0,
     "next_cursor": null
   }
   ```

### 4.1. Catalog availability and editing places

- `GET /api/experiences` and slot lists expose `available_reported` from the provider and `available_remaining` after active holds and confirmed reservations. A null count means capacity is unknown. A booking still requires server-side verification. Date filters accept UTC or an explicit offset.
- `GET /api/admin/places` accepts `limit` up to 500 and `offset`. The array has an `X-Total-Count` header for the current filters. `X-Place-Counts` is a JSON object of counts by status before applying the status filter.
- Send the last received `updated_at` as the `expected_updated_at` query parameter on `PATCH /api/admin/places/{place_id}`. A stale edit returns `409 PLACE_CHANGED`. Reload and compare changes before submitting again. Use the separate status endpoint to hide a place.
- `GET /api/ops/status` reports `future_open_slots` for verified experiences at active providers. This count includes slots that may still fail capacity or evidence checks. `providers_without_active_account` counts active providers with verified experiences and no active provider login.
- `GET /api/pois` and `GET /api/pois/{poi_id}` return `insight`: what visitors say about the place (`summary`, `tips`, `cautions`, `labels` as `{code: "ke"|"suy"}`, `people_count`, `latest_month`, `diet_note`, `position`), or `null`. A place known only from these stories has `verification_status: "community"`, `data_mode: "real"`, `data_status: "unverified"` and empty `source_evidence`.
- `GET /api/pois?label=ai:gia_dinh&label=gu:chup_anh` filters by repeatable label codes: codes of one group are alternatives, every requested group must match, and only `"ke"` labels count. An unknown code returns `422 UNKNOWN_LABEL`.
- A `poi` nested in another response (an experience, an itinerary stop) has no visitor story: its `insight` is always `null`. Read `GET /api/pois/{poi_id}` for it.
- `GET /api/pois*` also return `ticket_price_vnd` (`null` = unknown, `0` = free) and `trust`: `verified` (a valid approved source), `recheck` (the source lapsed or is missing), `community` (told by visitors), `simulated`.
- `GET /api/catalog/pois`, `POST /api/catalog/corridor` and `GET /api/h3/cells*` leave out `draft`, `hidden`, `rejected` and `pending` places, and simulated ones when `REAL_DATA_ONLY=true`. `min_price_vnd: null` means the price is unknown. Administrators search every published record with `GET /api/admin/geo-catalog/pois` (`admin:places`).

### 4.2. Taste and stop prices in trips

- `POST /api/itineraries/top5` accepts an optional `taste`: `companions`, `likes[]`, `identity`, `vibe[]`, `avoid[]`, `vegetarian`, `pace` (`thong_tha`, `vua`, `day`). Codes are those of `packages/shared/src/insight-labels.json` without their group prefix. An unknown code is a `422`. `POST /api/chat/concierge` reads the same taste from the message and returns it in `extracted_slots.taste`.
- A stop may be a free visit: `experience_id` and `slot_id` are `null`. Identify stops by `id` (`stop_id` in a preview). Only a stop with a slot can be booked; a saved stop says so in `bookable`.
- Each stop carries `cost_vnd` for the whole group, `cost_basis` (`listed`, `free`, `level`, `unknown`) and `price_level`. `cost_vnd` is `null` when the price is unknown. It is never `0` for that reason. `level` is an estimate.
- Each stop also carries `trust`, `people_count`, `hours_known`, `taste_reasons[]`, `taste_caution` and `diet_note`. A reason has `code`, `vi`, `en` and `source`: `ke` (said by visitors), `suy` (inferred) or `catalog`. A shared link and a collaboration invite leave out the reasons, the caution and the diet note.
- A trip total has `cost_estimated` (it holds at least one `level` price) and `unknown_price_count` (stops it leaves out). Show both next to the total.
- `notices[]` (`code`, `vi`, `en`) on Top 5, replan and concierge responses say what applies to the whole answer, for example that travel times are estimates. Concierge `assumptions` lists what it filled in for the traveler, such as the budget.
- `POST /api/itineraries/top5/select-and-hold` computes prices again on the server. With `confirm_hold: false` it saves the trip and holds no seats. The same `idempotency_key` from one account gives one trip, also when two requests arrive at once. A reused key returns the first trip, whatever the new body says.
- A collaboration proposal names a time slot as `{experience_id, slot_id}` and a free visit as `{stop_id}`.
- A saved Top 5 trip opens and can be edited while no routing provider is configured. Its new legs are estimates.

---

## 5. Authentication & Authorization Contract

- **Token Transport:**
  - Browser SPAs: HTTP-only `SameSite=Lax` cookies (`le_at` access token, `le_rt` rotating refresh token).
  - API / Service Clients: `Authorization: Bearer <RS256_JWT>`.
- **CSRF Defense:** Unsafe methods (`POST`, `PUT`, `PATCH`, `DELETE`) authenticated via cookies with an `Origin` header are verified against `CORS_ORIGINS`, `WEB_APP_URL`, and `PORTAL_APP_URL`.
- **RBAC Enforcement:** Deny-by-default (`require_user`, `require(P.*)`). Roles: `traveler`, `provider`, `operator`, `admin`. Admin routes require `amr: ["pwd", "otp"]` when MFA is enforced.

---

## 6. Idempotency Contract

- **Booking & Payment Checkout:** `PaymentTransaction` enforces unique `idempotency_key` (`POST /api/bookings/{booking_id}/checkout`) and idempotent IPN settlement (`/api/payments/vnpay/ipn`, `/api/payments/momo/ipn`).
- **B2B Bot Quote Intake:** `quotes.channel_message_id` enforces uniqueness on `(operator_org_id, channel, channel_message_id)`.
- **Notification Outbox:** `NotificationDelivery.idempotency_key` prevents duplicate emails/pushes.
- **M1–M5 Mutating Contracts:** Support optional `Idempotency-Key` HTTP header (max 128 chars); repeated requests with the same key return the original result without duplicate side effects.

---

## 7. Cross-Module Integration Contracts (`M1`–`M5`) & Legacy Compatibility

| Module | Contract / Schema | Compatibility Endpoints Preserved |
|---|---|---|
| **M1 (POI & QA)** | `POI`, `Entrance` (`entrance_id`, access point `[lon, lat]`), `ExperienceSlot` (`slot_id` nullable by `stop_type`), `h3_r9`, `data_version`, `AuditLog` | `GET /api/pois`, `GET /api/pois/{poi_id}`, `GET /api/experiences`, `GET /api/experiences/{id}/slots`, `GET /api/admin/place-imports*`, `GET /api/admin/places*` |
| **M2 (Routing & Matrix)** | `RouteRequest` → `RouteResult` for a directed leg. `MatrixRequest` → `MatrixResult` for directed cells. Both use `mode`, `departure_at`, `network_version` and report `distance_m`, `duration_sec` and `status`. | `POST /api/routing/route`, `POST /api/routing/road` (legacy), `GET /api/routing/capabilities`, `GET /api/geocoding/forward`. `POST /api/routing/matrix` is mock-only. |
| **M3 (AI Concierge)** | `StructuredTripRequest`, `tool_response` envelope, `session_revision` (optimistic revision on trip turns) | `POST /api/assistant/messages`, `POST /api/assistant/trips`, `GET /api/assistant/runs`, `GET /api/trips`, `GET /api/chat/status`, `POST /api/chat/message`, `GET /api/ai/prompts`. Deprecated: `POST /api/trips`, `POST /api/trips/{id}/plan`, `POST /api/trips/{id}/replan` |
| **M4 (3D GeoViz)** | Shared `selectedPOI` / `selectedEntrance` store, GeoJSON/GLB registry, plan timeline & decoded route geometry | `GET /api/models-3d/calibration`, `GET /api/models-3d/calibration/{model_id}`, `GET /api/landmark-stories/{model_id}`, `GET /api/journey/pilot` |
| **M5 (Planner & B2B)** | `PlanPreview`, `feasibility_status`, `feasibility_reasons[]`, `itinerary_id` + `version`, 15m hold/replan contract | `POST /api/itineraries/preview`, `POST /api/itineraries/plan`, `POST /api/itineraries/confirm`, `POST /api/bookings`, `GET /api/payments/status`, `/api/operator/*`, `/api/public/quotes/*` |
