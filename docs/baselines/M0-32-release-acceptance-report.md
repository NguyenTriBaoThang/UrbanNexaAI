# M0-32 Biên bản Nghiệm thu Hệ thống & Sẵn sàng Phát hành (`Release Acceptance`)

- **Task:** `M0-32` (`P0`) — Release cuối hệ thống
- **Scope:** Sau `M1`–`M5`, chạy E2E `50` yêu cầu hợp lệ / `10` yêu cầu vô nghiệm, kiểm backup, security, dữ liệu, hiệu năng, demo và rollback; phát hành release notes, artifact test, deployment & chuẩn bị tag release.
- **Recorded Timestamp:** `2026-12-10T16:45:47Z` (`foundation-ready` tag anchored on `c52c5c8`)
- **Governance Status:** **Khung nghiệm thu, bộ test 50/10, artifact kiểm chứng, CI release & Release Notes đã sẵn sàng và chạy đạt 100% trên nền P0 (`M0-01`–`M0-31`).** Việc cắt Git tag sản phẩm cuối `v1.0.0` và ký phát hành chính thức thực hiện sau khi các nhánh triển khai chi tiết `M1`–`M5` merge vào `main` và chạy lại workflow [.github/workflows/release.yml](../../.github/workflows/release.yml).

---

## 1. Test Artifacts & Release Automation

| Deliverable | Path | Purpose |
|---|---|---|
| **50/10 E2E Corpus** | [m032_e2e_workload_60.json](m032_e2e_workload_60.json) | 50 realistic feasible trip queries (`balanced`, `budget`, `nearby`, `relaxed`, `interests`; group `1..4`; multiple modes/windows) + 10 explicit infeasible edge queries |
| **Acceptance Runner** | [run_release_acceptance.py](../../scripts/run_release_acceptance.py) | Executes 50/10 workload, latency measurement, backup/restore drill, secret & deploy safety, dataset SHA-256 verification, demo & rollback toggles (`npm run test:release`) |
| **Machine Artifact Output** | [m032_release_acceptance_artifact.json](artifacts/m032_release_acceptance_artifact.json) | Latest recorded acceptance telemetry & drill summary |
| **Pytest Release Gate** | [test_release_acceptance.py](../../apps/api/tests/test_release_acceptance.py) | Enforces `50/50` feasible + `10/10` infeasible pass in CI |
| **Release Notes & Workflow** | [RELEASE_NOTES_v1.0.0.md](../RELEASE_NOTES_v1.0.0.md), [release.yml](../../.github/workflows/release.yml) | Standardized release workflow triggered on `v*.*.*` tags or `workflow_dispatch` |

---

## 2. Kết quả Nghiệm thu Thực tế (Observed Run `2026-12-10T16:45:47Z`)

| Hạng mục kiểm tra | Tiêu chí nghiệm thu | Kết quả thực đo | Trạng thái |
|---|---|---|---|
| **E2E 50 yêu cầu hợp lệ (`F01`–`F50`)** | 50/50 trả `200 OK` & `feasibility_status == "feasible"` | **`50 / 50` PASS** (`0` lỗi `5xx`) | **Đạt** |
| **E2E 10 yêu cầu vô nghiệm (`I01`–`I10`)** | Từ chối đúng miền (`422`: `NO_FEASIBLE_PLAN`, `NO_BOOKABLE_SLOTS`, `PINNED_STOP_NOT_AVAILABLE`, `VALIDATION_ERROR`) | **`10 / 10` PASS** (xác định rõ lý do vô nghiệm, không crash `500`) | **Đạt** |
| **Hiệu năng đo qua `/api/ops/metrics`** | `server_error_rate == 0`, `p95 <= 800 ms` SLO | `requests_measured: 62`, `errors_5xx: 0`, `avg: 58.65 ms`, `p50: 40.88 ms`, **`p95: 81.94 ms`**, `p99: 449.24 ms`, `max: 986.41 ms` | **Đạt** |
| **Backup & Restore Drill** | Sao lưu vật lý → khôi phục sang DB cô lập giữ nguyên toàn vẹn dòng | `pois: 5`, `entrances: 2`, `experiences: 4`, `slots: 5` khớp **100%** giữa DB gốc và DB khôi phục (+ `scripts/backup-postgres.{ps1,sh}` / `restore-postgres.{ps1,sh}`) | **Đạt** |
| **Security & Payment Gate** | Zero secret leaks, config HTTPS/CORS chuẩn, khóa thanh toán live | `secret_scan.py`: `1,185` files / `0` findings; `check_deploy_safety`: PASS; `/api/ops/metrics` `401`/`403` RBAC PASS; `PAYMENT_LIVE_APPROVED=false` khóa checkout live | **Đạt** |
| **Data & Migration Integrity** | 6 dataset baseline khớp byte size & SHA-256; single Alembic head | `6 / 6` datasets khớp SHA-256; `alembic heads` → **`0031_m0_frame_schema`** | **Đạt** |
| **Demo & Rollback Readiness** | Demo `M1`–`M5` thông suốt; tắt live payment & ML ranker tức thời | `run_milestone_demo` mock `10/10` bước PASS + hybrid-smoke PASS; `PAYMENT_LIVE_APPROVED=false` & `ENABLE_BOOTSTRAP_RANKER=false` + [RUNBOOK.md](../RUNBOOK.md) sẵn sàng | **Đạt** |

---

## 3. Lệnh Cắt Tag Release Cuối (`v1.0.0` — Sau Merge `M1`–`M5`)

Khi toàn bộ `M1`–`M5` đã merge vào `main` và [release.yml](../../.github/workflows/release.yml) xanh trên `postgis/postgis:16-3.4`:

```bash
git checkout main && git pull origin main
APP_ENV=test ROUTING_PROVIDER=mock python scripts/run_release_acceptance.py
git tag -a v1.0.0 -m "UrbanNexaAI v1.0.0 Release"
git push origin v1.0.0
```
