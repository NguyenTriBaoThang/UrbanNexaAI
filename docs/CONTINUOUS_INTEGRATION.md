# UrbanNexaAI — Continuous Integration, Shared Staging & Feature Flags (`M0-30`)

Defines how modules `M1`–`M5` integrate incrementally via small PRs, one shared staging seed, feature flags for unstable sub-modules, and milestone integration checks — guaranteeing an end-to-end demo at every milestone without waiting for all 5 groups.

---

## 1. Shared Staging Environment & Seed (`seed_staging_shared`)

Staging ([docker-compose.staging.yml](../docker-compose.staging.yml) & [.env.staging.example](../.env.staging.example)) is hydrated from one deterministic, idempotent script aligned with [m0_contracts.json](./contracts/fixtures/m0_contracts.json):

```bash
cd apps/api
alembic upgrade head
python -m scripts.sync_rbac
python -m scripts.seed_staging_shared
```

Or via Docker Compose init profile:
```bash
docker compose -f docker-compose.staging.yml --profile init run --rm staging-seed
```

- **Safety:** `seed_staging_shared.py` raises `RuntimeError` if `APP_ENV=production`.
- **Shared Assets Created:** 5 central HCMC Pilot POIs (`Bưu điện Trung tâm`, `Dinh Độc Lập`, `Chợ Bến Thành`, `Nhà thờ Tân Định`, `Bảo tàng Mỹ thuật`), `poi_entrances`, verified `Provider`, verified `Experience`, future open `ExperienceSlot`s, `Evidence`, `LandmarkStory`, `OperatorOrg`, and role test identities.

---

## 2. Feature Flags for Unstable / WIP Modules

Centralized in [feature_flags.py](../apps/api/app/core/feature_flags.py), [config.py](../apps/api/app/core/config.py), and [features.ts](../packages/shared/src/features.ts):

| Flag (`ENV VAR`) | Module | Stability | Prod Default | Staging Default | Purpose |
|---|---|---|---|---|---|
| `FEATURE_M1_H3_EXPERIMENTAL` | `M1` | `experimental` | `false` | `true` | Experimental H3 Res 9 automated clustering |
| `FEATURE_M2_MATRIX_V2` | `M2` | `experimental` | `false` | `true` | Time-dependent multi-modal matrix v2 engine |
| `FEATURE_M3_RAG_STREAMING` | `M3` | `beta` | `true` | `true` | Conversational trip SSE streaming |
| `FEATURE_M4_GEOVIZ_3D_TILES` | `M4` | `experimental` | `false` | `true` | 3D footprint extrusion tiles layer |
| `FEATURE_M5_B2B_QUOTES_LIVE` | `M5` | `experimental` | `false` | `false` | Live B2B quote payment settlement |
| `FEATURE_M1..M5_ENABLED` | `M1..M5` | `stable` | `true` | `true` | Module-level emergency kill switches (`require_feature` -> `503 FEATURE_DISABLED`) |

When M5 is disabled, the API still accepts VNPay and MoMo payment notifications and return requests so it can reconcile payments already in progress. Disabled WebSocket routes close with code `1013`.

Inspect flags at runtime via `GET /` (`features` key) or `GET /api/ops/features` (`P.OPS_READ`).

---

## 3. Small PRs & Per-Milestone Integration Demo

- **Small PRs:** Branch governance in [BRANCHING.md](../BRANCHING.md) plus advisory checks in [milestone-integration.yml](../.github/workflows/milestone-integration.yml) flag PRs modifying `>40` non-lockfile files.
- **Unblocked End-to-End Demo (`run_milestone_demo.py`):**
  ```bash
  # Mock-only walkthrough (runs cleanly even when DB/providers/modules are incomplete):
  python scripts/run_milestone_demo.py --mode mock

  # Hybrid API + shared staging seed + offline routing/LLM fallbacks:
  APP_ENV=test ROUTING_PROVIDER=mock python scripts/run_milestone_demo.py --mode hybrid-smoke
  ```
