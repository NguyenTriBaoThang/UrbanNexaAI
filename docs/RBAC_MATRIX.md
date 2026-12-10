# UrbanNexaAI — RBAC, Ownership & Security Access Matrix

> **Source of Truth:** [apps/api/app/api/permissions.py](../apps/api/app/api/permissions.py) and [apps/api/app/api/guards.py](../apps/api/app/api/guards.py)  
> Every route in FastAPI MUST declare either `public(reason)` or `require(P.*)` / `require_user(P.*)` (verified automatically by `apps/api/tests/test_rbac.py` and `test_security_access_matrix.py`).

---

## 1. Roles & Authentication Mechanisms

| Actor | Kind | Auth Mechanism | Default Scope |
|---|---|---|---|
| **Anonymous** | Guest | Unauthenticated (or share/invite/quote token) | Only reviewed `PUBLIC_ROUTES` |
| **`traveler`** | Human User | RS256 JWT (HTTP-only `le_at`/`le_rt` cookies or `Bearer`) | Account self-service, planner, trips, AI chat, bookings, reviews |
| **`provider`** | Human User | RS256 JWT + linked active `provider_id` | Account self-service + own POI/Experience/Slot/Booking decisions |
| **`operator`** | Human User | RS256 JWT + linked `operator_org_id` | Account self-service + own org B2B rate cards, quotes, reconciliation |
| **`admin`** | Human User | RS256 JWT + TOTP MFA (`amr: ["pwd","otp"]` in production) | Account self-service + platform moderation, places, RBAC, audit, ops |
| **`service_account`** | Machine Key | `Authorization: Bearer lek_<secret>` (never human routes) | Strictly `ops:read` (`SERVICE_GRANTABLE`) |

---

## 2. Default Role–Permission Matrix (`DEFAULT_GRANTS` & `SERVICE_GRANTABLE`)

| Permission | Traveler | Provider | Operator | Admin | Service Key | Scope & Ownership Rule |
|---|---|---|---|---|---|---|
| `account:read` | YES | YES | YES | YES | NO | Own `User` DTO only (`password_hash`/`mfa_secret` stripped) |
| `account:update` | YES | YES | YES | YES | NO | Own profile (`display_name`, `phone`) only |
| `account:password` | YES | YES | YES | YES | NO | Own password + current password verification |
| `account:mfa` | YES | YES | YES | YES | NO | Own TOTP secret & recovery codes (always permitted for MFA setup) |
| `account:sessions` | YES | YES | YES | YES | NO | Own `AuthSession` records (`DELETE` enforces `session.user_id == actor.id`) |
| `booking:read` | YES | YES | YES | YES | NO | Filtered strictly to `Booking.user_id == actor.id` |
| `booking:history` | YES | YES | YES | YES | NO | Owner `user_id`, target `provider_id`, or `admin` (`403` otherwise) |
| `itinerary:plan` | YES | NO | NO | NO | NO | Traveler role (`403 ROLE_FORBIDDEN` for non-traveler) |
| `itinerary:read` | YES | NO | NO | NO | NO | Owner `user_id == actor.id` (anonymous forbidden when `user_id` set) |
| `itinerary:list` | YES | NO | NO | NO | NO | Filtered strictly to `Itinerary.user_id == actor.id` |
| `itinerary:compare` | YES | NO | NO | NO | NO | Both itineraries owned by `actor.id` |
| `itinerary:versions` | YES | NO | NO | NO | NO | Owner `Itinerary.user_id == actor.id` |
| `itinerary:share` | YES | NO | NO | NO | NO | Owner `Itinerary.user_id == actor.id` |
| `itinerary:collaborate` | YES | NO | NO | NO | NO | High-entropy collaboration token + traveler session |
| `itinerary:feedback` | YES | NO | NO | NO | NO | Owner `Itinerary.user_id == actor.id` |
| `trip:use` | YES | NO | NO | NO | NO | Owner `Trip.user_id == actor.id` (`404` on foreign trip ID) |
| `notification:read` | YES | NO | NO | NO | NO | Own user notification feed |
| `recommendations:use` | YES | NO | NO | NO | NO | Own consent & interaction preferences |
| `chat:use` | YES | NO | NO | NO | NO | Traveler AI concierge session |
| `replan:advise` | YES | NO | NO | NO | NO | Owner `Itinerary.user_id == actor.id` |
| `replan:accept` | YES | NO | NO | NO | NO | Owner `Itinerary.user_id == actor.id` |
| `booking:create` | YES | NO | NO | NO | NO | Creates hold bound to `actor.id` (verified email required) |
| `booking:cancel` | YES | NO | NO | NO | NO | Owner `Booking.user_id == actor.id` (`404` for foreign IDs) |
| `booking:checkout` | YES | NO | NO | NO | NO | Owner `Booking.user_id == actor.id` (`404` for foreign IDs) |
| `review:write` | YES | NO | NO | NO | NO | Traveler who attended confirmed experience/stop |
| `provider:profile` | NO | YES | NO | NO | NO | Linked `actor.provider_id` record only |
| `provider:experience` | NO | YES | NO | NO | NO | `Experience.provider_id == actor.provider_id` |
| `provider:poi` | NO | YES | NO | NO | NO | POIs submitted by or hosting experiences of `actor.provider_id` (`403` otherwise) |
| `provider:evidence` | NO | YES | NO | NO | NO | Own provider targets only |
| `provider:slot` | NO | YES | NO | NO | NO | Slots belonging to `actor.provider_id` experiences |
| `provider:audit` | NO | YES | NO | NO | NO | Audit logs scoped to `actor.provider_id` |
| `provider:booking_read` | NO | YES | NO | NO | NO | Bookings targeting `actor.provider_id` only |
| `provider:booking_decide` | NO | YES | NO | NO | NO | Approve/reject only `Booking.provider_id == actor.provider_id` |
| `provider:slot_assist` | NO | YES | NO | NO | NO | AI slot helper for `actor.provider_id` |
| `provider:reviews` | NO | YES | NO | NO | NO | Reply to reviews on own experiences |
| `provider:analytics` | NO | YES | NO | NO | NO | Analytics for `actor.provider_id` only |
| `operator:quote` | NO | NO | YES | NO | NO | Scoped strictly to `Quote.org_id == actor.operator_org_id` |
| `operator:rate_card` | NO | NO | YES | NO | NO | Scoped strictly to `actor.operator_org_id` |
| `operator:reconcile` | NO | NO | YES | NO | NO | Scoped strictly to `actor.operator_org_id` |
| `operator:analytics` | NO | NO | YES | NO | NO | Scoped strictly to `actor.operator_org_id` |
| `operator:settings` | NO | NO | YES | NO | NO | Scoped strictly to `OperatorOrg.id == actor.operator_org_id` |
| `admin:dashboard` | NO | NO | NO | YES | NO | Admin MFA enforced in production |
| `admin:users` | NO | NO | NO | YES | NO | Protected (`ADMIN_REQUIRED`) — cannot be stripped from `admin` |
| `admin:providers` | NO | NO | NO | YES | NO | Provider review/approval & audit |
| `admin:moderation` | NO | NO | NO | YES | NO | Content & evidence QA moderation queue |
| `admin:duplicates` | NO | NO | NO | YES | NO | Duplicate POI merge |
| `admin:place_import` | NO | NO | NO | YES | NO | Candidate import promotion |
| `admin:audit` | NO | NO | NO | YES | NO | System-wide `AuditLog` read |
| `admin:integrations` | NO | NO | NO | YES | NO | Encrypted `IntegrationSecret` write-only API (`value` always masked `null`) |
| `admin:ai_tools` | NO | NO | NO | YES | NO | Admin prompt/AI management tools |
| `admin:bot` | NO | NO | NO | YES | NO | Quote intake bot config |
| `admin:system` | NO | NO | NO | YES | NO | System settings & metrics |
| `admin:models_3d` | NO | NO | NO | YES | NO | 3D model calibration updates |
| `admin:rbac` | NO | NO | NO | YES | NO | Protected (`ADMIN_REQUIRED`) — view/edit matrix |
| `admin:service_accounts` | NO | NO | NO | YES | NO | Protected (`ADMIN_REQUIRED`) — mint/revoke `lek_` keys |
| `admin:places` | NO | NO | NO | YES | NO | Publish/hide POIs & landmarks |
| `admin:content` | NO | NO | NO | YES | NO | Banners, articles & curated collections |
| `admin:analytics` | NO | NO | NO | YES | NO | Platform traffic analytics |
| `admin:reviews` | NO | NO | NO | YES | NO | Hide/restore user reviews |
| `ops:read` | NO | NO | NO | YES | YES | Only `SERVICE_GRANTABLE` permission; omits recipient emails/bodies |

---

## 3. Infrastructure Hardening & Privacy Controls

1. **MFA Gate for Admin:** When `ADMIN_MFA_REQUIRED=true` (automatic default in `production`), an admin token without OTP claim (`amr`) is restricted to `MFA_ENROLMENT_PERMISSIONS` (`account:read`, `account:mfa`); all other routes fail closed with `403 MFA_REQUIRED`.
2. **CORS & CSRF Defense:** `CORSMiddleware` uses explicit `CORS_ORIGINS` allowlist (`allow_credentials=True`; wildcard `*` rejected in `production`). Unsafe cookie-authenticated requests (`POST`, `PUT`, `PATCH`, `DELETE`) with mismatched `Origin` return `403 CSRF_ORIGIN_MISMATCH`.
3. **Rate Limiting & Login Throttling:** Fixed-window Redis buckets (`auth`, `chat`, `costly`, `general`) fail closed with `503 RATE_LIMIT_STORE_UNAVAILABLE` / `429 RATE_LIMITED`; wrong-password throttling counts `auth_events` across workers.
4. **Encrypted Secret Store:** Third-party credentials (`GOONG_*`, `GEMINI_*`, `OPENAI_*`, `VNPAY_*`, `MOMO_*`, `GOOGLE_CLIENT_SECRET`, `MESHY_API_KEY`) are encrypted at rest with Fernet (`INTEGRATION_SECRETS_KEY`) in `integration_secrets`; `GET /api/admin/integrations` returns `configured: true/false` with `value: null`.
