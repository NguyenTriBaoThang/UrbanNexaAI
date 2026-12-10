"""End-to-end M1-M5 milestone integration demo runner (M0-30).

Demonstrates an unbroken traveler + admin flow across M1-M5 without requiring
all 5 module teams to be 100% live yet, supporting two reproducible modes:
  - hybrid-smoke: FastAPI app + shared staging seed + feature-flag fallbacks
  - mock: Zero-DB mock dispatcher across M1-M5 contracts
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))


def run_mock_demo() -> dict:
    import mock_api_server

    trace_id = "m030-mock-demo-trace"
    steps = {}
    for step_name, method, path, body, idem in (
        ("M1_catalog", "GET", "/api/pois?category=heritage", None, None),
        ("M1_entrances", "GET", "/api/pois/poi-buu-dien-trung-tam/entrances", None, None),
        ("M2_routing_caps", "GET", "/api/routing/capabilities", None, None),
        ("M2_matrix", "POST", "/api/routing/matrix", None, None),
        ("M3_chat_message", "POST", "/api/chat/message", {"message": "2 người đi Quận 1 buổi sáng"}, None),
        ("M4_geoviz_cal", "GET", "/api/models-3d/calibration", None, None),
        ("M4_pilot", "GET", "/api/journey/pilot", None, None),
        ("M5_plan_preview", "POST", "/api/itineraries/preview", None, None),
        ("M5_booking_hold", "POST", "/api/bookings", {"slot_id": "slot-20261215-0900"}, "demo-idem-1"),
        ("M5_payment_status", "GET", "/api/payments/status", None, None),
    ):
        status, payload = mock_api_server.dispatch_mock_request(method, path, body=body, idempotency_key=idem)
        if status not in (200, 201):
            raise RuntimeError(f"Mock demo failed at {step_name}: {status} {payload}")
        steps[step_name] = status
    return {"mode": "mock", "trace_id": trace_id, "steps_passed": len(steps), "steps": steps}


def run_hybrid_smoke_demo(client=None, db_session=None) -> dict:
    """Execute end-to-end M1-M5 flow against FastAPI + shared staging seed."""
    from app.adapters.llm.provider import NotConfiguredLLMProvider
    from app.api.dependencies import get_llm_provider
    from app.auth import generate_rsa_keypair
    from app.core.config import settings
    from app.db.base import Base
    from app.db.session import get_db
    from app.main import app
    from app.models.entities import Experience, User
    from app.services.rbac_service import sync_catalog
    from fastapi.testclient import TestClient
    from scripts.seed_staging_shared import seed_shared_staging
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from tests.helpers import bearer_for

    orig_routing = settings.routing_provider
    orig_secret = settings.app_signing_secret
    orig_fallback = settings.llm_fallback_enabled
    orig_real_only = settings.real_data_only
    orig_kid = settings.auth_jwt_key_id
    orig_priv = settings.auth_jwt_private_key_b64

    settings.routing_provider = "mock"
    settings.app_signing_secret = orig_secret or "m0-30-milestone-demo-secret"
    settings.llm_fallback_enabled = True
    settings.real_data_only = False

    engine = None
    owns_client = client is None or db_session is None
    if owns_client:
        if not settings.auth_jwt_private_key_b64:
            priv_b64, _ = generate_rsa_keypair(bits=2048)
            settings.auth_jwt_key_id = settings.auth_jwt_key_id or "milestone-demo-key"
            settings.auth_jwt_private_key_b64 = priv_b64
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        local_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        db_session = local_session()
        sync_catalog(db_session)
        app.dependency_overrides[get_db] = lambda: db_session
        app.dependency_overrides[get_llm_provider] = lambda: NotConfiguredLLMProvider()
        client = TestClient(app)

    try:
        app.dependency_overrides[get_llm_provider] = lambda: NotConfiguredLLMProvider()
        seed_counts = seed_shared_staging(db_session)
        traveler = db_session.scalar(select(User).where(User.email == "staging-traveler@urbannexa.test"))
        admin = db_session.scalar(select(User).where(User.email == "staging-admin@urbannexa.test"))
        exp = db_session.get(Experience, "exp-buu-dien-heritage-walk")
        assert traveler and admin and exp, "Shared staging seed must create traveler, admin, and pilot experience."

        t_headers = {**bearer_for(traveler), "X-Trace-ID": "m030-hybrid-demo-trace"}
        a_headers = {**bearer_for(admin, amr=("pwd", "otp")), "X-Trace-ID": "m030-hybrid-demo-trace"}

        root = client.get("/", headers={"X-Trace-ID": "m030-hybrid-demo-trace"})
        assert root.status_code == 200 and "features" in root.json()

        # M1: Catalog POI verification
        pois = client.get("/api/pois", headers=t_headers)
        assert pois.status_code == 200 and any(p["id"] == "poi-buu-dien-trung-tam" for p in pois.json())

        # M2: Routing capabilities (hybrid/mock safe fallback while M2 matrix v2 stabilizes)
        caps = client.get("/api/routing/capabilities", headers=t_headers)
        assert caps.status_code == 200

        # M3: Chat constraint extraction via offline fallback without live LLM dependency
        chat = client.post(
            "/api/chat/message",
            headers=t_headers,
            json={"message": "2 người, từ 09:00 đến 16:00, đi bộ, ngân sách 600.000 đồng, thích di sản"},
        )
        assert chat.status_code == 200
        constraints = chat.json()["structured_constraints"]

        # M4: GeoViz pilot & calibration readiness
        pilot = client.get("/api/journey/pilot", headers=t_headers)
        assert pilot.status_code == 200 and pilot.json()["ready_experiences"] >= 1

        # M5: Slot-aware planner preview -> confirm -> hold -> cancel -> sandbox status check
        plan_req = {
            "require_verified": True,
            "start_at": "2030-10-01T01:00:00Z",
            "end_at": "2030-10-01T09:00:00Z",
            "group_size": constraints["group_size"],
            "budget_vnd": constraints["budget_vnd"],
            "transport_mode": constraints["travel_mode"],
            "locked_experience_ids": [exp.id],
            "intent_weights": {"heritage": 1.0},
            "origin_latitude": 10.7798,
            "origin_longitude": 106.6999,
            "destination_latitude": 10.7798,
            "destination_longitude": 106.6999,
        }
        prev = client.post("/api/itineraries/preview", headers=t_headers, json=plan_req)
        assert prev.status_code == 200, prev.text
        conf = client.post(
            "/api/itineraries/confirm",
            headers=t_headers,
            json={"confirmation_token": prev.json()["confirmation_token"], "plan": plan_req},
        )
        assert conf.status_code == 200 and conf.json()["feasibility_status"] == "feasible"
        itinerary_id = conf.json()["itinerary_id"]
        stop_id = conf.json()["stops"][0]["id"]

        hold = client.post(
            "/api/bookings",
            headers=t_headers,
            json={"itinerary_id": itinerary_id, "itinerary_stop_id": stop_id, "quantity": 2},
        )
        assert hold.status_code == 201, hold.text
        cancel = client.post(
            f"/api/bookings/{hold.json()['id']}/cancel",
            headers=t_headers,
            json={"reason": "M0-30 milestone demo cleanup"},
        )
        assert cancel.status_code == 200 and cancel.json()["status"] == "cancelled"

        pay = client.get("/api/payments/status", headers=t_headers)
        assert pay.status_code == 200 and pay.json()["payment_live_approved"] is False

        ops_feat = client.get("/api/ops/features", headers=a_headers)
        assert ops_feat.status_code == 200 and ops_feat.json()["features"]["feature_m1_enabled"] is True

        return {
            "mode": "hybrid-smoke",
            "trace_id": "m030-hybrid-demo-trace",
            "seeded": seed_counts,
            "itinerary_id": itinerary_id,
            "booking_status_after_cleanup": cancel.json()["status"],
            "features": ops_feat.json()["features"],
        }
    finally:
        settings.routing_provider = orig_routing
        settings.app_signing_secret = orig_secret
        settings.llm_fallback_enabled = orig_fallback
        settings.real_data_only = orig_real_only
        settings.auth_jwt_key_id = orig_kid
        settings.auth_jwt_private_key_b64 = orig_priv
        if owns_client:
            if client is not None:
                client.close()
            app.dependency_overrides.clear()
            if db_session is not None:
                db_session.close()
            if engine is not None:
                engine.dispose()


def main() -> int:
    os.environ.setdefault("APP_ENV", "test")
    os.environ.setdefault("ROUTING_PROVIDER", "mock")
    parser = argparse.ArgumentParser(description="Run M0-30 M1-M5 cross-module milestone demo.")
    parser.add_argument("--mode", choices=("hybrid-smoke", "mock"), default="hybrid-smoke")
    args = parser.parse_args()
    result = run_mock_demo() if args.mode == "mock" else run_hybrid_smoke_demo()
    print(json.dumps({"status": "ok", **result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
