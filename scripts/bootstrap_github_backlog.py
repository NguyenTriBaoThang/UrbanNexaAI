"""Bootstrap GitHub labels, milestones (M0-M5, Release), and M0-01..M0-32 issues for UrbanNexaAI."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

REPO = "NguyenTriBaoThang/UrbanNexaAI"

LABELS = [
    {"name": "P0", "color": "B60205", "description": "Mandatory scope for urban acceptance"},
    {"name": "P1", "color": "FBCA04", "description": "Post-baseline enhancement"},
    {"name": "P2", "color": "0E8A16", "description": "Inter-province or EV expansion"},
    {"name": "bug", "color": "D73A4A", "description": "Defect report"},
    {"name": "contract", "color": "5319E7", "description": "Cross-module schema, API, or store contract"},
    {"name": "blocked", "color": "000000", "description": "Blocked by dependency or missing credentials"},
    {"name": "M0", "color": "006B75", "description": "Shared Core Foundation"},
    {"name": "M1", "color": "0E8A16", "description": "POI Data Layer & QA"},
    {"name": "M2", "color": "1D76DB", "description": "Smart Routing & Matrix"},
    {"name": "M3", "color": "5319E7", "description": "AI Concierge & ML Ranker"},
    {"name": "M4", "color": "0052CC", "description": "3D GeoViz & Map UI"},
    {"name": "M5", "color": "D93F0B", "description": "Planner, Booking & B2B Quotes"},
]

MILESTONES = [
    ("M0 - Shared Core Foundation", "Standardization, contracts, shared shells, and CI/CD baseline"),
    ("M1 - POI Data Layer & QA", "POI/entrance/slot schema, H3 Res 9 indexing, Admin QA"),
    ("M2 - Smart Routing & Matrix", "RouteRequest/MatrixResult, travel-time matrix"),
    ("M3 - AI Concierge & ML Ranker", "StructuredTripRequest, RAG/tools, context-aware ranking"),
    ("M4 - 3D GeoViz & Map UI", "Shared selection store, GLB registry, 3D city & route view"),
    ("M5 - Planner, Booking & B2B Quotes", "PlanPreview, seat hold, sandbox payment, B2B quote"),
    ("Release", "Final E2E verification and UrbanNexaAI release"),
]

M0_TASKS = [
    ("M0-01", "Chụp baseline repo", "None", ["M0", "P0"]),
    ("M0-02", "Kiểm kê mã nguồn", "M0-01", ["M0", "P0"]),
    ("M0-03", "Kiểm tra chức năng cũ", "M0-01", ["M0", "P0"]),
    ("M0-04", "Chốt danh tính dự án", "M0-02, M0-03", ["M0", "P0"]),
    ("M0-05", "Chuyển repo", "M0-04", ["M0", "P0"]),
    ("M0-06", "Quy tắc Git", "M0-05", ["M0", "P0"]),
    ("M0-07", "Quản trị backlog", "M0-06", ["M0", "P0"]),
    ("M0-08", "Bảo toàn tài sản", "M0-02", ["M0", "P0"]),
    ("M0-09", "README mới", "M0-04, M0-05", ["M0", "P0"]),
    ("M0-10", "Technical Document", "M0-02, M0-04", ["M0", "P0"]),
    ("M0-11", "Sơ đồ kiến trúc", "M0-10", ["M0", "P0", "contract"]),
    ("M0-12", "Đặc tả API", "M0-11", ["M0", "P0", "contract"]),
    ("M0-13", "Đặc tả dữ liệu", "M0-11", ["M0", "P0", "contract"]),
    ("M0-14", "Quyết định kỹ thuật (ADR)", "M0-10", ["M0", "P0", "contract"]),
    ("M0-15", "Tài liệu vận hành", "M0-05, M0-08", ["M0", "P0"]),
    ("M0-16", "Thiết kế sản phẩm", "M0-04", ["M0", "P0"]),
    ("M0-17", "Kiến trúc mã", "M0-02, M0-11", ["M0", "P0"]),
    ("M0-18", "Môi trường phát triển", "M0-08, M0-15", ["M0", "P0"]),
    ("M0-19", "Database nền", "M0-18", ["M0", "P0"]),
    ("M0-20", "Schema khung", "M0-13, M0-19", ["M0", "P0", "contract"]),
    ("M0-21", "Backend nền", "M0-12, M0-17", ["M0", "P0", "contract"]),
    ("M0-22", "Auth và quyền", "M0-21", ["M0", "P0"]),
    ("M0-23", "Giao diện User/Admin", "M0-04, M0-16, M0-21", ["M0", "P0"]),
    ("M0-24", "Shared state và mock", "M0-12, M0-23", ["M0", "P0", "contract"]),
    ("M0-25", "CI chuẩn", "M0-06, M0-18", ["M0", "P0"]),
    ("M0-26", "Test baseline", "M0-03, M0-25", ["M0", "P0"]),
    ("M0-27", "An toàn triển khai", "M0-08, M0-22", ["M0", "P0"]),
    ("M0-28", "Quan sát hệ thống", "M0-21", ["M0", "P0"]),
    ("M0-29", "Hợp đồng liên module", "M0-12, M0-13, M0-20, M0-24", ["M0", "P0", "contract"]),
    ("M0-30", "Tích hợp liên tục", "M0-25, M0-29", ["M0", "P0"]),
    ("M0-31", "Bàn giao nền P0 (foundation-ready)", "M0-01..M0-30", ["M0", "P0"]),
    ("M0-32", "Release cuối hệ thống", "M0-31, M1..M5", ["M0", "P0"]),
]


def gh_request(method: str, path: str, token: str, payload: dict | None = None):
    url = f"https://api.github.com/repos/{REPO}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        if exc.code == 422 and "already_exists" in body:
            return None
        raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {body}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap UrbanNexaAI GitHub backlog.")
    parser.add_argument("--apply", action="store_true", help="Apply labels, milestones, and issues via GitHub API.")
    parser.add_argument("--dry-run", action="store_true", help="Preview plan without calling GitHub API (default).")
    args = parser.parse_args()

    if not args.apply:
        print(f"[DRY-RUN] Repository: {REPO}")
        print(f"[DRY-RUN] Labels: {len(LABELS)} -> {[l['name'] for l in LABELS]}")
        print(f"[DRY-RUN] Milestones: {len(MILESTONES)} -> {[m[0] for m in MILESTONES]}")
        print(f"[DRY-RUN] M0 Issues: {len(M0_TASKS)} (M0-01 .. M0-32)")
        return 0

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("Error: GITHUB_TOKEN environment variable is required with --apply.", file=sys.stderr)
        return 1

    for label in LABELS:
        gh_request("POST", "/labels", token, label)
    existing_ms = {m["title"]: m["number"] for m in gh_request("GET", "/milestones?state=all", token)}
    for title, desc in MILESTONES:
        if title not in existing_ms:
            created = gh_request("POST", "/milestones", token, {"title": title, "description": desc})
            if created:
                existing_ms[title] = created["number"]

    m0_ms = existing_ms.get("M0 - Shared Core Foundation")
    rel_ms = existing_ms.get("Release")
    existing_issues = {i["title"] for i in gh_request("GET", "/issues?state=all&per_page=100", token)}
    for code, title, deps, labels in M0_TASKS:
        issue_title = f"[{code}] {title}"
        if issue_title in existing_issues:
            continue
        ms = rel_ms if code == "M0-32" else m0_ms
        body = f"**Task Code:** `{code}`\n**Dependencies:** {deps}\n**Board:** See `docs/baselines/M0-07-backlog.md`."
        gh_request("POST", "/issues", token, {"title": issue_title, "body": body, "labels": labels, "milestone": ms})
    print("GitHub backlog sync completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
