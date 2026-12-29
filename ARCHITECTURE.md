# UrbanNexaAI — System Architecture Specification

> **Living Architecture Specification (Synchronized with Repository State)**  
> **Repository:** [UrbanNexaAI](https://github.com/NguyenTriBaoThang/UrbanNexaAI) (originated from [LocalExplorerAI](https://github.com/NguyenTriBaoThang/LocalExplorerAI)) · **Last Synchronized:** `2026-12-10` · **Branch:** `main` · **Version:** `1.0.0-m0`

---

## 1. Architecture Overview

**UrbanNexaAI** (*An Intelligent GeoAI Platform for Urban Discovery, Context-Aware Recommendations, and Slot-Aware Itinerary Optimization*) structures urban tourism around a **four-layer temporal-spatial hierarchy**:

```text
Physical POI (PostGIS Point SRID 4326 + Target H3 R9)
   └── Experience (Curated Activity)
         └── ExperienceSlot (Time Window + Capacity + Version)
               └── Feasible Itinerary / Booking (Route Legs + 15-min Seat Hold)
```

![UrbanNexaAI System Architecture](./assets/diagrams/system-architecture.jpg)

---

## 2. High-Level Monorepo Structure

```text
UrbanNexaAI/
├── apps/
│   ├── web/           # Traveler SPA (React 18.3, Vite 6, TypeScript 5.6, Leaflet, Three.js :8080)
│   ├── portal/        # Partner, Operator & Admin Portal (React 18.3, Vite 6, Tailwind :8081)
│   └── api/           # FastAPI Backend (Python 3.12+, Uvicorn, SQLAlchemy 2.0, Alembic :8000)
├── docs/              # Technical Document, API/Data specs, M0 baseline & governance records
├── docs-site/         # Static documentation portal (Vite + React, GitHub Pages)
├── models/            # Versioned ML artifacts & metadata (ai-ranker, quote-win, e5, flood-risk)
├── models_3d/         # 3D landmark calibration registry (calibration.json)
├── data/              # Curated/staged catalogs, OSM extracts, training & demo datasets
├── scripts/           # DB ops, secret scan, GitHub backlog sync & ML pipelines
└── docker-compose.yml # Orchestration (web :8080, portal :8081, api :8000, worker, postgis, redis)
```

---

## 3. Component & Dependency Architecture

### 3.1 User / Admin → FastAPI → Domain Modules → PostGIS, Worker & Providers

```mermaid
flowchart TB
    subgraph Actors["Clients & Presentation Layer"]
        Traveler["User / Traveler\n(apps/web :8080)"]
        Staff["Admin / Partner / Operator\n(apps/portal :8081)"]
    end

    subgraph Gateway["FastAPI API Gateway & Security Middleware (apps/api :8000)"]
        MW["X-Request-ID · CORS · Security Headers · CSRF Origin · Rate Limit · RS256/RBAC Guards"]
    end

    subgraph Modules["FastAPI Domain Modules (M1–M5)"]
        Catalog["catalog / places_admin / admin (M1)\nPOI, Experience, Slot, Staging QA, H3"]
        Routing["routing (M2)\nDirections, Distance Matrix, Weather/Flood"]
        Chat["assistant / chat / ai / trips / ml (M3)\nAssistant, Prompt v3.3.0, E5/Ranker"]
        Geo3D["models_3d / meshy / stories (M4)\nGLB Registry, Calibration, 3D Assets"]
        Planner["planner / bookings / operator (M5)\nHeuristic Solver, Seat Hold, B2B Quotes"]
    end

    subgraph Persistence["Storage, Workers & External Providers"]
        PostGIS[("PostgreSQL 16 + PostGIS 3.4\n(SRID 4326 · SQLite in local dev)")]
        Redis[("Redis 7\nRate Limits & Worker Heartbeat")]
        Worker["Background Workers\n(scripts/worker.py Outbox · Meshy Poller)"]
        Providers["External Providers\n(Goong · OpenAI/Gemini · Open-Meteo · VNPay/MoMo · Meshy · Telegram/Zalo)"]
    end

    Traveler --> MW
    Staff --> MW
    MW --> Catalog
    MW --> Routing
    MW --> Chat
    MW --> Geo3D
    MW --> Planner

    %% Explicit cross-module dependencies (acyclic)
    Planner -->|"reads verified POIs & open slots"| Catalog
    Planner -->|"requests distance/ETA matrix"| Routing
    Planner -->|"requests candidate scores"| Chat
    Chat -->|"extracts trip & calls solver"| Planner
    Chat -->|"searches POIs & experiences"| Catalog
    Geo3D -->|"links 3D assets to POI IDs"| Catalog

    Catalog --> PostGIS
    Routing --> PostGIS
    Chat --> PostGIS
    Geo3D --> PostGIS
    Planner --> PostGIS

    MW --> Redis
    Planner -->|"enqueues email/push outbox"| PostGIS
    Catalog -->|"enqueues provider notices"| PostGIS
    Worker -->|"polls NotificationDelivery & MeshyJob"| PostGIS
    Worker -->|"publishes heartbeat"| Redis

    Routing --> Providers
    Chat --> Providers
    Geo3D --> Providers
    Planner --> Providers
    Worker --> Providers
```

### 3.2 Explicit Dependency Matrix

| Module | Owner | Depends On | Exposes To | Forbidden Dependencies |
|---|---|---|---|---|
| **M0 Core (`auth`, `core`, `db`)** | `M0` | PostGIS, Redis | `M1`–`M5` | Must never depend on `M1`–`M5` domain routers |
| **M1 (`catalog`, `places_admin`, `admin`)** | `M1` | `M0` Core, PostGIS | `M2`, `M3`, `M4`, `M5` | Must not call `planner` or `bookings` |
| **M2 (`routing`, `open_meteo`, `flood`)** | `M2` | `M0` Core, External Providers (Goong/Open-Meteo) | `M5` (`planner`), `M3` (`chat`) | Must not mutate POI/booking state |
| **M3 (`assistant`, `chat`, `ai`, `trips`, `ml`)** | `M3` | `M0` Core, `M1` (`catalog`), `M5` (`planner` service), LLM Providers | `Traveler Web`, `Portal` | Must not bypass solver feasibility checks |
| **M4 (`models_3d`, `meshy`, `landmark_stories`)** | `M4` | `M0` Core, `M1` (`poi_id` ref), Meshy.ai | `Traveler Web (/map-3d)`, `Portal` | Must not alter slot/booking inventory |
| **M5 (`planner`, `bookings`, `operator*`, `provider`)** | `M5` | `M0` Core, `M1` (POI/Slots), `M2` (Matrix), `M3` (Ranker Gate), VNPay/MoMo, Worker | `Traveler Web`, `Portal` | Single-writer on slot capacity (`version` lock) |

---

## 4. Core Entity-Relationship Diagram (ERD)

> Aligned with SQLAlchemy models in `apps/api/app/models/entities.py`, `auth_entities.py`, `trip_entities.py`, `insight_entities.py`, and Alembic head `0039_place_references` (frame schema: `0031_m0_frame_schema`; `M0` owns the core frame schema & legacy bridge; `M1` owns domain/business migrations on `POI`/`POIEntrance`/`POIFootprint`).

```mermaid
erDiagram
    User ||--o{ AuthSession : maintains
    User ||--o{ Itinerary : owns
    User ||--o{ Booking : places
    User ||--o{ Trip : starts
    User ||--o{ AuditLog : triggers
    User ||--o{ NotificationDelivery : receives

    Provider ||--o{ User : employs
    Provider ||--o{ POI : operates
    Provider ||--o{ Experience : offers

    PlaceImportBatch ||--o{ PlaceImportCandidate : contains
    PlaceImportCandidate }o--o| POI : promotes_to

    POI ||--o{ POIEntrance : has_gates
    POI ||--o{ POIFootprint : has_footprint
    POI ||--o{ Experience : hosts
    POI ||--o{ ItineraryStop : visited_at
    POIEntrance ||--o{ ItineraryStop : enters_via
    POI ||--o{ MeshyJob : generates_3d
    POI ||--o{ LandmarkStory : narrates
    POI ||--o{ PlaceReview : receives
    POI ||--o| PlaceInsight : told_by_visitors

    Experience ||--o{ ExperienceSlot : schedules
    ExperienceSlot ||--o{ ItineraryStop : allocates
    ExperienceSlot ||--o{ Booking : reserves

    Itinerary ||--o{ ItineraryStop : contains
    Itinerary ||--o{ ItineraryVersion : versions
    Itinerary ||--o{ ItineraryLeg : routes
    Itinerary ||--o{ ItineraryEditProposal : proposes
    ItineraryStop ||--o{ ItineraryLeg : connects_legs
    Booking ||--o{ PaymentTransaction : settles
    Booking ||--o{ BookingEvent : logs

    Trip ||--o{ TripMessage : records
    Trip ||--o{ TripItinerary : produces
    Trip ||--o{ TripProposal : replans

    OperatorOrg ||--o{ User : members
    OperatorOrg ||--o{ RateCard : maintains
    RateCard ||--o{ RateCardItem : prices
    OperatorOrg ||--o{ TourTemplate : templates
    OperatorOrg ||--o{ Quote : issues
    Quote ||--o{ QuoteRevision : revises
    Quote ||--o{ CostActual : reconciles
    Quote ||--o{ PaymentTransaction : collects_deposit

    User {
        string id PK
        string email UK
        string role "traveler | provider | operator | admin"
        string provider_id FK
        string operator_org_id FK
        boolean mfa_enabled
        int token_version
    }

    POI {
        string id PK
        string stable_key UK
        string provider_id FK
        string name
        string district
        float latitude
        float longitude
        geometry geom "PostGIS Point SRID 4326"
        string h3_r9
        string category
        string verification_status "verified | community | simulated | ..."
        int data_revision
        string data_version
    }

    PlaceInsight {
        string poi_id PK, FK
        string source_key UK
        json labels "code: ke | suy"
        text summary
        int people_count
        string latest_month
        json poi_values "POI columns as last imported"
        boolean active
        boolean created_poi
    }

    POIEntrance {
        string id PK
        string poi_id FK
        string label
        string access_type "main | pedestrian | dropoff | wheelchair | ticket_gate"
        geometry geom "PostGIS Point SRID 4326"
        boolean is_primary
        boolean active
    }

    POIFootprint {
        string id PK
        string poi_id FK
        geometry geom "PostGIS MultiPolygon SRID 4326"
        float height_m
        int levels
        string glb_model_id
    }

    Experience {
        string id PK
        string poi_id FK
        string provider_id FK
        string title
        bigint price_vnd
        int duration_min
        boolean is_indoor
        json intent_tags
    }

    ExperienceSlot {
        string id PK
        string experience_id FK
        datetime start_at
        datetime end_at
        int capacity_total
        int available_reported
        string status "open | full | tentative | cancelled"
        int version "optimistic lock"
    }

    PlaceImportBatch {
        string id PK
        string source_name
        string source_sha256
        int record_count
    }

    PlaceImportCandidate {
        string id PK
        string batch_id FK
        string status "pending | approved | rejected"
        string matched_poi_id FK
        float similarity_score
    }

    Itinerary {
        string id PK
        string user_id FK
        datetime start_at
        datetime end_at
        int group_size
        bigint budget_vnd
        string status "feasible | infeasible"
        int current_version
        int version "legacy bridge"
        string data_version
        string network_version
    }

    ItineraryStop {
        string id PK
        string itinerary_id FK
        string stop_type "experience_slot | poi_visit | transit_waypoint"
        string experience_id FK "nullable outside experience_slot"
        string slot_id FK "nullable outside experience_slot"
        string poi_id FK
        string entrance_id FK
        int stop_order
        int position "legacy bridge"
        boolean is_locked
    }

    ItineraryLeg {
        string id PK
        string itinerary_id FK
        int itinerary_version
        int leg_order
        string from_stop_id FK
        string to_stop_id FK
        int distance_m
        int duration_s
        string status "ok | fallback_haversine | unavailable"
        string data_version
        string network_version
    }

    Booking {
        string id PK
        string user_id FK
        string slot_id FK
        int quantity
        string status "pending_provider | awaiting_payment | confirmed | cancelled | expired"
        datetime hold_expires_at
        bigint amount_vnd
    }

    PaymentTransaction {
        string id PK
        string booking_id FK
        string quote_id FK
        string provider "vnpay | momo"
        string provider_reference UK
        string status "created | pending | succeeded | failed"
        bigint amount_vnd
    }

    AuditLog {
        string id PK
        string actor_id FK
        string action
        string entity_type
        string entity_id
        json payload
    }
```

---

## 5. Sequence Diagrams

### 5.1 Sequence 1 — Chọn lịch, Tối ưu tuyến & Giữ chỗ (Itinerary Selection & Booking)

```mermaid
sequenceDiagram
    autonumber
    actor User as Traveler
    participant Web as apps/web (:8080)
    participant API as FastAPI Gateway (:8000)
    participant Chat as chat / trips (M3)
    participant Catalog as catalog (M1)
    participant Routing as routing (M2)
    participant Planner as planner / bookings (M5)
    participant DB as PostGIS / SQLite
    participant Provider as Goong / VNPay-MoMo
    participant Worker as Outbox Worker

    User->>Web: Nhập yêu cầu hoặc chọn tham số Planner
    Web->>API: POST /api/assistant/messages (SSE) hoặc POST /api/itineraries/preview
    API->>Chat: Trích xuất ràng buộc (thời gian, ngân sách, sở thích, số người)
    Chat->>Planner: Yêu cầu lập lịch khả thi
    Planner->>Catalog: Lấy POI đã duyệt & ExperienceSlot còn chỗ
    Catalog->>DB: SELECT pois, experiences, experience_slots
    DB-->>Catalog: Danh sách slot khả dụng
    Planner->>Routing: Tính ma trận thời gian/khoảng cách (m/s)
    Routing->>Provider: Goong Directions / Cache (hoặc Mock)
    Provider-->>Routing: Travel-time matrix & polylines
    Planner->>Planner: Lọc cứng khung giờ/ngân sách + chấm điểm (rule-baseline-v1)
    Planner->>DB: Lưu Itinerary & ItineraryVersion
    Planner-->>Web: Trả PlanPreview / SSE itinerary + reason codes
    Web-->>User: Hiển thị lịch trình, bản đồ lộ trình & nút đặt chỗ

    User->>Web: Chọn điểm dừng & bấm Giữ chỗ (15 phút)
    Web->>API: POST /api/bookings (itinerary_id, stop_id, slot_id, quantity)
    API->>Planner: Khóa lạc quan (slot.version)
    Planner->>DB: Cập nhật available_reported, tạo Booking (hold 15m)
    Planner-->>Web: 201 Booking (awaiting_payment)
    User->>Web: Thanh toán Sandbox (VNPay / MoMo)
    Web->>API: POST /api/bookings/{id}/checkout
    API->>Provider: Tạo phiên thanh toán ký HMAC
    Provider-->>API: IPN Callback (/api/payments/{provider}/ipn)
    API->>DB: Xác nhận Booking + ghi NotificationDelivery outbox
    Worker->>DB: Quét outbox (FOR UPDATE SKIP LOCKED)
    Worker-->>User: Gửi email / Web Push xác nhận
```

### 5.2 Sequence 2 — Publish POI (Staging Intake → Admin QA → H3/PostGIS → Audit)

```mermaid
sequenceDiagram
    autonumber
    actor Admin as Admin / Data Steward
    participant Portal as apps/portal (:8081)
    participant API as FastAPI Gateway (:8000)
    participant PlacesAdmin as places_admin / admin (M1)
    participant DB as PostGIS / SQLite
    participant Worker as Outbox Worker

    Note over Admin,DB: Nguồn dữ liệu: OSM Overpass, nguồn chính thống hoặc data/raw/Sai_Gon_Places.xlsx
    Admin->>Portal: Mở Admin → Staging Places / Import Batch
    Portal->>API: GET /api/admin/place-imports/{batch_id}/candidates
    API->>PlacesAdmin: Kiểm tra quyền RBAC (admin:places + MFA)
    PlacesAdmin->>DB: Truy vấn PlaceImportCandidate & so khớp trùng lặp (similarity >= 0.88)
    DB-->>Portal: Danh sách ứng viên kèm cảnh báo trùng & tọa độ

    Admin->>Portal: Chuẩn hóa địa chỉ, danh mục, giờ mở cửa, (M1: gán ô H3 Res 9) & bấm Approve
    Portal->>API: POST /api/admin/place-imports/{batch_id}/candidates/{id}/promote
    API->>PlacesAdmin: Kiểm chứng tính đầy đủ tọa độ SRID 4326 & chính sách fail-closed
    PlacesAdmin->>DB: Tạo/Cập nhật POI & Experience (status=verified)
    PlacesAdmin->>DB: Ghi AuditLog (actor_id, action="place_import.promote", before/after diff)
    PlacesAdmin-->>Portal: 200 Promoted POI

    Note over Portal,Worker: Luồng đối tác gửi POI mới cũng đi qua hàng đợi duyệt tương tự
    API->>DB: Ghi NotificationDelivery báo kết quả duyệt cho đối tác (nếu có)
    Worker->>DB: Đọc outbox & gửi thông báo
    Portal-->>Admin: Cập nhật trạng thái Đã Publish trên bản đồ & Production Catalog
```

### 5.3 Insight bundles (what visitors say about a place)

`apps/api/scripts/import_insights.py` reads one JSON bundle (`saigon-insights-v1`) and writes `pois` and `place_insights` in a single transaction. It is a command, not an API route.

1. The whole bundle is validated first (`app/schemas/place_insights.py`). One bad point stops the run.
2. A point that matches an existing place adds its insight and leaves the place's fields and status alone. A point with no match creates a place with `verification_status = community`.
3. Each bundle is the full list. A missing point is withdrawn: the insight goes inactive, and a place the import created is archived, never deleted. A bundle made before the last imported one is refused unless `--allow-older` is given.
4. Fields an administrator edited are not overwritten. A place an administrator hid stays hidden.

`community` places appear on place pages, in the place list and its label filters, and in directions. They also appear in a home collection when an administrator adds them. The planner (`M5`), chat (`M3`), corridor suggestions and booking leave them out. Label codes live in `packages/shared/src/insight-labels.json`, with an identical copy in `apps/api/app/core/insight_labels.json` that a test compares. See [M1](./docs/product/M1-dia-diem.md) for the status rules and open defects. The conditions that decide where a place may appear live in `apps/api/app/services/place_insights.py`.

---

## 6. Smart Route Planning & ML Gate

```mermaid
flowchart LR
    Req["PlanRequest\n(start_at, end_at, budget_vnd, group_size, locked_stops)"] --> Stage1["Stage 1: Hard Feasibility\nOpening hours · Slot capacity · Budget · Return deadline"]
    Stage1 --> Stage2["Stage 2: Travel-Time Matrix (M2)\nGoong / TTL Cache / Mock (meters & seconds)"]
    Stage2 --> Stage3["Stage 3: Candidate Ranking Gate (M3)\nDefault: rule-baseline-v1\nOpt-in: bootstrap_xgboost_pilot (blocked unless verified gate passes)"]
    Stage3 --> Out["Feasible Itinerary\n(ItineraryStop + Road Segments + Reason Codes)"]
```

---

## 7. Deployment Architecture

```mermaid
flowchart TB
    Internet["Public Internet"] --> Proxy["Reverse Proxy / HTTPS Termination"]

    subgraph Stack["Docker Compose Stack (docker-compose.yml / .prod.yml)"]
        WebC["web (:8080)\napps/web Nginx"]
        PortalC["portal (:8081)\napps/portal Nginx"]
        APIC["api (:8000)\nFastAPI Uvicorn"]
        WorkerC["worker\npython -m scripts.worker"]
        PostgresDB[("db (:5432)\nPostgreSQL 16 + PostGIS 3.4")]
        RedisDB[("redis (:6379)\nRedis 7-alpine")]
    end

    Pages["GitHub Pages\n(docs-site/dist)"] -. "CI Deploy" .-> Internet
    Proxy --> WebC
    Proxy --> PortalC
    Proxy --> APIC
    APIC --> PostgresDB
    APIC --> RedisDB
    WorkerC --> PostgresDB
    WorkerC --> RedisDB
```

---

## 8. Security & Hardening Summary

- **Authentication & Sessions:** RS256 JWT access tokens (`900s`) + HTTP-only `SameSite=Lax` rotating refresh cookies with replay theft detection (`token_version`).
- **Passwords & MFA:** Argon2id password hashing; RFC 6238 TOTP two-factor authentication mandatory for `admin` in production.
- **RBAC & Guards:** Deny-by-default permissions (`app/api/permissions.py`) across `traveler`, `provider`, `operator`, and `admin`, plus resource ownership enforcement.
- **HTTP & Secret Protection:** `X-Request-ID` tracing, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Cache-Control: no-store` on `/api/auth`, CSRF `Origin` checks, Fernet-encrypted integration secrets, and CI secret scanning (`scripts/secret_scan.py`).
