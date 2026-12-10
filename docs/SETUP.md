# UrbanNexaAI — Clean Environment Setup Guide

This guide describes how to set up **UrbanNexaAI** from a clean machine without copying production secrets.

---

## 1. Prerequisites

| Tool | Minimum Version | Purpose |
|---|---|---|
| **Git + Git LFS** | Git `2.40+`, `git-lfs` `3.x` | Clone repository and pull 9 `.glb` landmark assets (`apps/web/public/models_3d/`) |
| **Python** | `3.12` or `3.13` | FastAPI backend (`apps/api`) and repository utility scripts |
| **Node.js & npm** | Node `20+`, npm `10+` | Frontend builds (`apps/web`, `apps/portal`, `docs-site`) and `commitlint` |
| **Docker & Compose** *(optional)* | Docker `24+`, Compose v2 | PostgreSQL 16 + PostGIS 3.4, Redis 7, and containerized stack |

---

## 2. Clone & Pull LFS Assets

```bash
git lfs install
git clone https://github.com/NguyenTriBaoThang/UrbanNexaAI.git
cd UrbanNexaAI
git lfs pull
```

---

## 3. Environment Configuration (`.env`)

1. Copy `.env.example` to `.env` at the repo root (and `apps/api/.env` if running `uvicorn` directly inside `apps/api`):
   ```powershell
   Copy-Item .env.example .env
   Copy-Item .env.example apps/api/.env
   ```
2. **Never use hardcoded paths from legacy folders** (e.g., avoid `LoaclExplorerAI`). For local SQLite development inside `apps/api`, use:
   ```ini
   APP_ENV=development
   DATABASE_URL=sqlite:///./local_explorer.sqlite3
   ```
   Or for PostgreSQL + PostGIS (recommended for spatial parity):
   ```ini
   DATABASE_URL=postgresql+psycopg://postgres:postgres@127.0.0.1:5432/urbannexa
   ```
3. **Generate required RS256 JWT keys** (required in every environment):
   ```powershell
   cd apps/api
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python -m scripts.generate_auth_keys
   ```
   Copy the generated `AUTH_JWT_KEY_ID` and `AUTH_JWT_PRIVATE_KEY_B64` into `.env`.
4. **Generate Fernet master key** (needed if configuring Goong, LLM, or VNPay/MoMo keys in the Admin Integrations portal):
   ```powershell
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
   Set `INTEGRATION_SECRETS_KEY=<output>` in `.env`.
5. **Offline / Mock-Safe Local Mode (No External Keys Required):**
   ```ini
   ROUTING_PROVIDER=mock
   LLM_FALLBACK_ENABLED=true
   ```

---

## 4. Database Migrations & RBAC Sync

From `apps/api` (with `.venv` activated):

```powershell
# Apply all Alembic migrations up to head (0030_quote_channel_msg)
alembic upgrade head

# Synchronize RBAC roles & permissions (idempotent)
python -m scripts.sync_rbac
```

> **Note:** If you copy an older SQLite snapshot (`0024` or earlier), always run `alembic upgrade head` before starting the API; otherwise authenticated queries fail due to missing `users.operator_org_id` ([M0-03](./baselines/M0-03-smoke-report.md)).

---

## 5. Install & Run Applications Locally

| Service | Directory | Install | Start Command | Local URL |
|---|---|---|---|---|
| **Backend API** | `apps/api` | `pip install -r requirements.txt` | `uvicorn app.main:app --reload --host 0.0.0.0 --port 8000` | `http://localhost:8000/docs` |
| **Traveler Web** | `apps/web` | `npm ci` | `npm run dev` | `http://localhost:8080` |
| **Partner & Admin Portal** | `apps/portal` | `npm ci` | `npm run dev` | `http://localhost:8081` |
| **Docs Site** | `docs-site` | `npm ci` | `npm run dev` | `http://localhost:5173` |
| **M0 Contract Mock** | repo root | — | `python scripts/mock_api_server.py --port 8010` | `http://127.0.0.1:8010/health` |

---

## 6. Clean-Environment Verification

```powershell
# Backend lint, migrations & unit/integration suite
cd apps/api
.\.venv\Scripts\python.exe -m ruff check app/ tests/ --select E9,F63,F7,F82
$env:APP_ENV="test"
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q

# Frontends
cd ../web && npm run test && npm run lint && npm run build
cd ../portal && npm run lint && npm run build
cd ../../docs-site && npm run build

# Secret scan
cd .. && .\apps\api\.venv\Scripts\python.exe scripts/secret_scan.py
```
