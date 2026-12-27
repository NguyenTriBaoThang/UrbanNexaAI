# UrbanNexaAI: Intelligent GeoAI Platform — Partner, Operator & Admin Portal (`apps/portal`)

> **Dedicated Governance, POI H3 QA, Partner Slot Management & B2B Tour Operator Console**  
> **Stack:** React 18.3 · TypeScript 5.6 · Vite 6 · Tailwind CSS · Leaflet · Three.js  
> **Default Port:** `8081` (Proxies `/api` to `http://127.0.0.1:8000` and `/images/places/` to `http://127.0.0.1:8080`)

---

## 1. Admin POI Management & H3 Spatial QA Pipeline

The [H3 cell manager](../../docs/product/h3-poi-workspace.md) at `/admin/h3-pois` compares the live catalog with the District 1 reference layer. It uses standard H3 indexes from coordinates at resolutions 7–11. Run `npm run test:h3` on Node 22.6+ to verify grouping, deduplication and road intersections.

`apps/portal` isolates operational, partner, and administrative workflows from the public traveler web app (`apps/web`), enforcing role-based and permission-based guards (`provider`, `operator`, `admin`) plus TOTP MFA when required.

<p align="center">
  <img src="../../assets/diagrams/admin-poi-qa-pipeline.jpg" alt="UrbanNexaAI Admin POI Management and QA Pipeline" width="100%"/>
</p>

<p align="center">
  <img src="../../assets/screenshots/provider.png" alt="UrbanNexaAI Partner, Operator and Admin Portal" width="92%"/>
</p>

---

## 2. Role Workspaces & Capabilities

| Workspace | Target Role | Core Modules |
|---|---|---|
| **Partner Portal (`/partner`)** | `provider` | Dashboard & analytics, Experience & recurring Slot calendar management, Booking holds & confirmations, Owned POI submissions, Source Evidence uploads, AI Slot Assistant, Customer review responses, Audit trail. |
| **Tour Operator Console (`/operator`)** | `operator` | B2B Quote & Margin Copilot: Supplier rate cards, customized tour quote builder, margin floor guardrails, shareable customer quote links & deposit tracking, quote-vs-actual cost reconciliation, ROI analytics. |
| **Admin Governance Console (`/admin`)** | `admin` | Multi-source POI intake & staging quarantine (`CSV`/`XLSX`/`OSM`), Map-based validation & H3 Resolution 9 cell assignment, Partner onboarding review (`approve`/`reject`/`suspend`), Editorial Guides & Collections CMS, 3D Landmark Stories & Meshy 3D jobs, Flood-risk & AI tools, RBAC permission matrix, Encrypted integration secrets, System operations & audit logs. |

---

## 3. Access Control & Lifecycle Rules

1. **Role & Permission Guards (`src/auth/guards.tsx`):**
   - Every route checks both the authenticated session role and granular database permissions (e.g., `provider:experience`, `operator:quote`, `admin:rbac`).
2. **Partner Verification Lifecycle:**
   - Self-registered partners start in `pending` status: they can inspect the portal and update their application profile, while publishing experiences or slots stays locked (`PROVIDER_NOT_APPROVED`) until an administrator verifies their dossier.
3. **Administrator MFA Enforcement:**
   - Accounts with TOTP enabled complete a single-use MFA ticket challenge (`/api/auth/login/mfa`). When `ADMIN_MFA_REQUIRED=true` (default in production), administrators without MFA are guided directly to enrollment before accessing admin routes.

---

## 4. Local Development & Build

```powershell
cd apps/portal

# Install dependencies
npm ci

# Start Vite dev server at http://localhost:8081
npm run dev

# Type-check & build production bundle
npm run lint
npm run build
```

> **Multi-Account Local Testing Tip:** Because `localhost:8080` and `localhost:8081` share cookies on the `localhost` domain during local development, open `http://localhost:8081` in an **Incognito / Private** window (or a second browser profile) when testing `provider` or `admin` alongside a `traveler` session on `http://localhost:8080`. In Docker/production, separate origins or host-only cookies isolate sessions automatically.
