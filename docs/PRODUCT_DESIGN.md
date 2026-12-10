# UrbanNexaAI — Product Design, UX Flows & Design System Specification

| Field | Value |
|---|---|
| **Document Version** | `1.0.0-m0` |
| **Task** | `M0-16` (P0) — Thiết kế sản phẩm |
| **Design Direction** | **Tourism Hospitality + Intelligent GeoAI** (paired with UrbanNexaAI brand assets) |
| **Token Source** | [docs/design-tokens.json](./design-tokens.json) · `apps/web/src/design-system.css` · `apps/portal/tailwind.config.js` |
| **Implementation Target** | `M0-23` (UI Redesign & Shared Shells) + `M1`–`M5` feature tracks |

---

## 1. Visual Direction & Design Tokens

**UrbanNexaAI** combines warm, trustworthy urban travel storytelling (editorial place cards, clear pricing, itinerary timelines, human-friendly Vietnamese/English copy) with high-precision GeoAI clarity (Midnight Ocean Navy `#06101E`, Emerald-Mint `#10B981`/`#00E5A3`, Cyan `#06B6D4`, hexagonal spatial cues, and 3D Digital Twin views):

- **Dual Themes:**
  - **GeoAI Night / Twilight (`dark`, default hero mood):** Deep navy canvas (`#06101E` / `#0B192C`), luminous emerald (`#10B981`) & cyan (`#06B6D4`) accents, crisp `#F1F5F9` typography — showcases 3D WebGL cityscapes and glowing route paths.
  - **Sunlit Travel Daylight (`light`):** Warm sand-ivory canvas (`#F7F5F0` / `#FFFDF9`), deep maritime navy ink (`#0F2747`), accessible emerald (`#047857`) & warm amber (`#F59E0B`) — optimized for outdoor mobile reading and Portal data tables.
- **Typography:** `Be Vietnam Pro` across both Web and Portal (`tabular-nums` for prices, durations, distances, and slot capacities).
- **Machine-Readable Tokens:** Defined in [docs/design-tokens.json](./design-tokens.json).

---

## 2. Target Personas

| Persona | Role | Goals & Needs | Primary Surface |
|---|---|---|---|
| **Minh Anh (26, Urban Explorer)** | Traveler | Discovers authentic workshops/heritage cafes in District 1/Pilot wards; wants real open-slot certainty, not dead pins | `apps/web` (`/`, `/explore`, `/places/:id`, `/map-3d`) |
| **Hoàng Nam (31, Weekend Group Planner)** | Traveler | Plans a 1–2 day trip with friends by budget & travel mode; tweaks stops via AI Chat and compares versions | `apps/web` (`/chat`, `/planner`, `/itinerary/:id`, `/compare`, `/collaborate/:token`) |
| **Cô Lan (Craft Workshop Host)** | Partner (`provider`) | Publishes experiences, manages seat slots, receives booking notifications with minimal admin friction | `apps/portal` (`/partner/*`) |
| **Đức Thắng (GeoAI Steward / Operator)** | Admin / Operator | Audits OSM/field-survey POIs on map with H3 Res 9 QA, calibrates 3D GLBs, generates B2B tour quotes with margin safety | `apps/portal` (`/admin/*`, `/operator/*`) |

---

## 3. Core User, Partner, Operator & Admin Flows

1. **Traveler Discovery → AI Concierge → Slot Hold Flow:**
   `Home (3D Hero + Quick AI Prompt)` → `AI Concierge (/chat) or Smart Planner (/planner)` → `Feasible Plan Preview (Timeline + Synchronized Map + Reason Codes)` → `Select Stop & Slot (15-min Hold)` → `Sandbox Checkout (VNPay / MoMo)` → `Saved Pass & Post-Trip Review`.
2. **Partner Onboarding & Slot Flow:**
   `Register / Apply (/register)` → `Admin Approval` → `Create POI & Experience` → `Open ExperienceSlots (date, start/end, capacity)` → `Confirm/Manage Traveler Requests`.
3. **Admin POI QA & H3 Flow (`M1` target):**
   `Import Batch (OSM / Excel)` → `Map & Duplicate Check (>= 0.88)` → `Normalize Address / Opening Hours / H3 R9 Cell` → `Approve & Publish` → `Audit Log & Monitoring`.
4. **Tour Operator B2B Flow:**
   `Rate Card Extraction` → `New Quote (/operator/quotes/new)` → `Margin Guard & Win Optimizer` → `Send Public Quote (/q/:token)` → `Post-Tour Reconciliation`.

---

## 4. Sitemap & Existing vs New Feature Separation

### 4.1 Traveler Web (`apps/web :8080`)

| Route | Status | Classification | Redesign / M0-23 & M1–M5 Scope |
|---|---|---|---|
| `/` | Existing | Core | Redesign Hero with Tourism + GeoAI prompt bar, brand banner/visuals, pilot ward discovery cards & 3D WebGL preview |
| `/explore`, `/places`, `/places/:placeId`, `/experiences/:id` | Existing | Core | Unified filter bar, travel cards with slot certainty badges, shared `selectedPOI` map sync |
| `/chat` | Existing | Core (`M3`) | Split conversational AI Concierge + live itinerary preview + quick travel prompt chips |
| `/planner`, `/itinerary/:id`, `/compare`, `/history` | Existing | Core (`M5`) | Slot-aware timeline, road legs (`m`/`s`), feasibility reasons, version diff |
| `/map-3d` | Existing | Core (`M4`) | 3D Digital Twin GLB viewer synced with shared `selectedPOI` / `selectedEntrance` store |
| `/shared/:token`, `/collaborate/:token`, `/q/:token`, `/q/result` | Existing | Core (`M5`) | Preserved public share, collaboration, and quote checkout routes |
| `/guides`, `/guides/:slug`, `/provider`, `/about`, `/profile`, `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email` | Existing | Core (`M0`) | Preserved routes; apply UrbanNexaAI design tokens & responsive header/footer |
| `/m1-qa-preview` *(or Hub section)* / Module Status Drawer | **New (`M0-23`)** | Placeholder (`M1–M5`) | Clean placeholder cards/routes for upcoming M1 H3 Explorer, M2 Matrix Inspector, M3/M4/M5 integration hooks |

### 4.2 Partner, Operator & Admin Portal (`apps/portal :8081`)

| Area / Route | Status | Classification | Scope |
|---|---|---|---|
| `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`, `/account` | Existing | Core (`M0`) | Preserved auth/MFA flows with UrbanNexaAI branding |
| `/partner/*` (overview, experiences, bookings, calendar, places, reviews, slot-assistant, evidence, activity) | Existing | Core (`M5`/`M1`) | Preserved routes; unified sidebar shell |
| `/operator/*` (overview, quotes, rate-cards, reconcile, margin, roi, settings) | Existing | Core (`M5`) | Preserved B2B quote copilot routes |
| `/admin/*` (overview, partners, users, rbac, places, imports, reviews, content, site-settings, integrations, ops, ai-tools, flood-risk, meshy, landmark-stories, audit) | Existing | Core (`M0`/`M1`) | Preserved admin routes + unified navigation |
| `/admin/h3-coverage` *(or QA tab)* & `/admin/module-hub` | **New (`M0-23`)** | Placeholder (`M1–M5`) | Placeholder screens for `M1` H3 Res 9 QA coverage, `M2` Routing Matrix testbed, `M4` GeoJSON/GLB registry |

---

## 5. Responsive Wireframes

### Desktop (`>= 1280px`) — Traveler AI Trip & Map Workspace
```text
+----------------------------------------------------------------------------------+
| [Hex Logo] UrbanNexaAI   Explore | AI Chat | Planner | 3D City | Partners  [VI|EN] [Theme] [Auth] |
+----------------------------------------------------------------------------------+
| HERO / WORKSPACE HEADER (Banner / 3D Cityscape + Quick AI Prompt Input)          |
+-----------------------------------------+----------------------------------------+
| LEFT PANE (42% - Scrollable Cards/Chat) | RIGHT PANE (58% - Sticky Map / 3D)     |
| - Feasibility Badge & Summary KPIs      | +------------------------------------+ |
| - Stop 1: [Slot Confirmed 09:00]        | | Interactive Leaflet / 3D Map       | |
|   -> Leg: 620 m · 8 min walking         | | - Entrance Pins + H3 Hex Overlay   | |
| - Stop 2: [POI Visit 10:30]             | | - Selected POI Drawer Card         | |
| [Reserve Slot (15m Hold)] [Compare]     | +------------------------------------+ |
+-----------------------------------------+----------------------------------------+
```

### Tablet (`768px – 1279px`) & Mobile (`< 768px`)
- **Tablet:** Two-column compact split (`48% / 52%`) or collapsible map drawer; top navigation collapses secondary links into compact menu.
- **Mobile:** Single-column stack with sticky bottom segmented toggle (`[List / Chat]` ↔ `[Map / 3D]`), minimum `44×44 px` touch targets, and bottom-sheet POI detail card.

---

## 6. UI States Specification (Loading, Empty, Error)

| State | Standard Component Pattern | Required Content & Behavior |
|---|---|---|
| **Loading** | Shimmer skeleton cards matching final card dimensions; SSE step indicator (`"Đang kiểm tra slot..."` / `"Calculating route..."`) | Never block whole page if only one panel fetches; disable duplicate submit while mutating |
| **Empty** | Centered icon + plain-language explanation + primary CTA (e.g., `"Chưa có lịch trình nào"` → `"Tạo lịch trình với AI"` / `"Reset filters"`) | Distinguish `"no matching filters"` from `"unseeded/simulated environment"` |
| **Error** | Inline alert banner with `error.message`, actionable recovery button (`Thử lại` / `Enable offline fallback`), and collapsible `Request ID` | Never expose stack traces or raw SQL; show explicit infeasible reasons (budget, closing hour, seat capacity) |

---

## 7. Accessibility (WCAG 2.1 AA) & i18n Standards

1. **Accessibility (`a11y`):**
   - Color contrast `>= 4.5:1` for body text and `>= 3:1` for large headings/UI borders in both Light and Dark themes.
   - Keyboard navigation: visible `:focus-visible` ring (`2px solid var(--brand-secondary)`), skip-to-content link, `Escape` closes modals/drawers, and ARIA landmarks (`<header>`, `<nav>`, `<main>`, `<footer>`, `aria-live="polite"` for chat/toast/offline notices).
   - Motion safety: honor `@media (prefers-reduced-motion: reduce)` on 3D tilt, radar pulse, and background hero animations.
2. **Internationalization (`i18n`):**
   - Supported locales: **`vi`** (default) and **`en`**, persisted in user/local preference (`i18n.ts`).
   - All UI labels, reason codes, error messages, and date/currency helpers (`Intl.NumberFormat('vi-VN')` VND, `Asia/Ho_Chi_Minh` 24h time) must come from typed dictionary keys — zero hardcoded untranslated strings on new M0–M5 screens.
