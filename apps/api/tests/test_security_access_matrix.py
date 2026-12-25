"""M0-22 Access matrix, 401/403, cross-resource ownership, CORS, rate limit, and secret privacy tests."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from geoalchemy2.elements import WKTElement

from app.api.permissions import (
    ADMIN_REQUIRED,
    DEFAULT_GRANTS,
    MFA_ENROLMENT_PERMISSIONS,
    SERVICE_GRANTABLE,
    registry,
)
from app.core.config import Settings, settings
from app.models.auth_entities import AuthSession
from app.models.entities import (
    POI,
    Booking,
    Experience,
    Itinerary,
    OperatorOrg,
    Provider,
    Quote,
)
from app.services.rbac_service import create_service_account
from tests.helpers import bearer_for, make_user, sign_in

REPO_ROOT = Path(__file__).resolve().parents[3]
RBAC_MATRIX_DOC = REPO_ROOT / "docs" / "RBAC_MATRIX.md"


def test_rbac_matrix_doc_matches_code_permissions_1_to_1():
    assert RBAC_MATRIX_DOC.is_file(), "docs/RBAC_MATRIX.md must exist"
    content = RBAC_MATRIX_DOC.read_text(encoding="utf-8")

    documented: dict[str, dict[str, str]] = {}
    for line in content.splitlines():
        if line.startswith("| `") and "` |" in line:
            cols = [cell.strip().strip("`") for cell in line.strip("|").split("|")]
            if len(cols) >= 6:
                perm, traveler, provider, operator, admin, svc = cols[:6]
                documented[perm] = {
                    "traveler": traveler,
                    "provider": provider,
                    "operator": operator,
                    "admin": admin,
                    "service": svc,
                }

    assert set(documented.keys()) == registry.names()
    for perm, grants in documented.items():
        for role in ("traveler", "provider", "operator", "admin"):
            expected = "YES" if perm in DEFAULT_GRANTS[role] else "NO"
            assert grants[role] == expected, f"Mismatch in docs/RBAC_MATRIX.md for {role} on {perm}"
        expected_svc = "YES" if perm in SERVICE_GRANTABLE else "NO"
        assert grants["service"] == expected_svc

    assert {"admin:rbac", "admin:users", "admin:service_accounts"} == ADMIN_REQUIRED
    assert {"account:read", "account:mfa"} == MFA_ENROLMENT_PERMISSIONS


def test_role_matrix_401_403_mfa_and_service_account_boundaries(client, db_session, monkeypatch):
    # Unauthenticated calls return 401 with request_id and without internal info
    for protected in (
        "/api/auth/me",
        "/api/bookings",
        "/api/provider/me",
        "/api/operator/me/org",
        "/api/admin/dashboard",
    ):
        res = client.get(protected, headers={"X-Request-ID": "sec-401-probe"})
        assert res.status_code == 401, protected
        assert res.json()["error"]["request_id"] == "sec-401-probe"

    org = OperatorOrg(name="Matrix Ops", slug="matrix-ops", settings={})
    db_session.add(org)
    db_session.flush()

    traveler = make_user(db_session, "traveler")
    provider = make_user(db_session, "provider")
    operator = make_user(db_session, "operator", operator_org_id=org.id)
    admin = make_user(db_session, "admin")
    _, svc_key = create_service_account(db_session, "ci-monitor", ["ops:read"], None)
    svc_headers = {"Authorization": f"Bearer {svc_key}"}

    # Cross-role 403 checks
    assert client.get("/api/admin/dashboard", headers=bearer_for(traveler)).status_code == 403
    assert client.get("/api/admin/dashboard", headers=bearer_for(provider)).status_code == 403
    assert client.get("/api/admin/dashboard", headers=bearer_for(operator)).status_code == 403
    assert client.get("/api/provider/me", headers=bearer_for(traveler)).status_code == 403
    assert client.get("/api/provider/me", headers=bearer_for(admin)).status_code == 403
    assert client.get("/api/operator/me/org", headers=bearer_for(traveler)).status_code == 403

    # Service account allowed ONLY ops:read, blocked everywhere else
    assert client.get("/api/ops/status", headers=svc_headers).status_code == 200
    assert client.get("/api/admin/dashboard", headers=svc_headers).status_code == 403
    assert client.get("/api/bookings", headers=svc_headers).status_code == 403

    # Admin MFA gate enforced when ADMIN_MFA_REQUIRED=True
    monkeypatch.setattr(settings, "admin_mfa_required", True)
    no_mfa_res = client.get("/api/admin/dashboard", headers=bearer_for(admin, amr=("pwd",)))
    assert no_mfa_res.status_code == 403
    assert no_mfa_res.json()["error"]["code"] == "MFA_REQUIRED"
    assert client.get("/api/auth/me", headers=bearer_for(admin, amr=("pwd",))).status_code == 200
    assert client.get("/api/admin/dashboard", headers=bearer_for(admin, amr=("pwd", "otp"))).status_code == 200


def test_cross_user_cross_provider_and_cross_operator_isolation(client, db_session, sample_experience):
    from tests.conftest import add_slot

    owner = make_user(db_session, "traveler", email="owner-traveler@example.test")
    other = make_user(db_session, "traveler", email="other-traveler@example.test")

    # 1. Traveler profile & session privacy: never expose secret columns, cannot revoke sibling session
    me = client.get("/api/auth/me", headers=bearer_for(owner))
    assert me.status_code == 200
    assert not ({"password_hash", "mfa_secret", "recovery_code_hashes"} & set(me.json().keys()))

    owner_session = AuthSession(
        user_id=owner.id,
        family_id="fam-owner-1",
        refresh_hash="hash-owner-session-1",
        expires_at=datetime.fromisoformat("2030-10-18T10:00:00+00:00"),
        absolute_expires_at=datetime.fromisoformat("2030-11-18T10:00:00+00:00"),
    )
    db_session.add(owner_session)
    db_session.flush()
    assert client.delete(f"/api/auth/sessions/{owner_session.id}", headers=bearer_for(other)).status_code == 404

    # 2. Itinerary cross-user ownership
    now = datetime.fromisoformat("2030-10-18T02:00:00+00:00")
    itin = Itinerary(
        user_id=owner.id,
        group_size=2,
        budget_vnd=500000,
        start_at=now,
        end_at=now.replace(hour=6),
        status="draft",
    )
    db_session.add(itin)
    db_session.flush()
    assert client.get(f"/api/itineraries/{itin.id}", headers=bearer_for(other)).status_code == 403

    # 3. Booking cross-user ownership (history -> 403, cancel -> 404 without revealing existence)
    slot = add_slot(db_session, sample_experience)
    booking = Booking(
        user_id=owner.id,
        provider_id=sample_experience.provider_id,
        experience_id=sample_experience.id,
        slot_id=slot.id,
        quantity=1,
        amount_vnd=100000,
        currency="VND",
        status="pending_provider",
    )
    db_session.add(booking)
    db_session.commit()
    assert client.get(f"/api/bookings/{booking.id}/history", headers=bearer_for(other)).status_code == 403
    assert (
        client.post(
            f"/api/bookings/{booking.id}/cancel", json={"reason": "hijack"}, headers=bearer_for(other)
        ).status_code
        == 404
    )
    other_bookings = client.get("/api/bookings", headers=bearer_for(other)).json()
    assert other_bookings == []

    # 4. Provider cross-tenant isolation
    other_prov = Provider(name="Sibling Provider", status="active", verification_status="verified")
    db_session.add(other_prov)
    db_session.flush()
    prov_poi = POI(
        name="Other Provider POI",
        description="Owned elsewhere",
        district="Tân Định",
        latitude=10.789,
        longitude=106.691,
        geom=WKTElement("POINT(106.691 10.789)", srid=4326),
        category="culture",
        address="289 Hai Bà Trưng",
        submitted_by_provider_id=sample_experience.provider_id,
        verification_status="pending",
    )
    db_session.add(prov_poi)
    other_user_prov = make_user(db_session, "provider", provider_id=other_prov.id, email="prov-other@example.test")
    db_session.commit()

    patch_foreign = client.patch(
        f"/api/provider/pois/{prov_poi.id}",
        json={
            "name": "Hijacked POI",
            "description": "Attempt",
            "district": "Tân Định",
            "latitude": 10.789,
            "longitude": 106.691,
            "category": "culture",
            "address": "289 Hai Bà Trưng",
        },
        headers=bearer_for(other_user_prov),
    )
    assert patch_foreign.status_code == 403
    assert patch_foreign.json()["error"]["code"] == "POI_FORBIDDEN"

    # 5. Operator cross-org quote isolation
    org_a = OperatorOrg(name="Org Alpha", slug="org-alpha", settings={})
    org_b = OperatorOrg(name="Org Beta", slug="org-beta", settings={})
    db_session.add_all([org_a, org_b])
    db_session.flush()
    quote_a = Quote(
        org_id=org_a.id,
        code="QT-ALPHA-01",
        customer_name="Private Alpha Client",
        status="draft",
    )
    db_session.add(quote_a)
    op_b = make_user(db_session, "operator", operator_org_id=org_b.id, email="op-b@example.test")
    db_session.commit()
    assert client.get(f"/api/operator/quotes/{quote_a.id}", headers=bearer_for(op_b)).status_code == 404


def test_cors_csrf_and_encrypted_secret_store_never_leak(client, db_session, monkeypatch):
    # Wildcard CORS rejected in production when credentials are enabled
    with pytest.raises(ValueError, match="Wildcard CORS"):
        Settings(app_env="production", cors_origins="*")

    # Allowed CORS origin echoes header; arbitrary origin is not granted Access-Control-Allow-Origin
    allowed = client.options(
        "/health",
        headers={"Origin": "http://localhost:8080", "Access-Control-Request-Method": "GET"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:8080"

    disallowed = client.options(
        "/health",
        headers={"Origin": "https://evil.example.net", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in disallowed.headers

    # Cookie-authenticated state mutation from foreign Origin fails with 403 CSRF_ORIGIN_MISMATCH
    traveler = make_user(db_session, "traveler")
    sign_in(client, traveler)
    csrf = client.post("/api/auth/logout", headers={"Origin": "https://evil.example.net"})
    assert csrf.status_code == 403
    assert csrf.json()["error"]["code"] == "CSRF_ORIGIN_MISMATCH"

    # Encrypted secret store round-trip masks secrets from admin listing
    monkeypatch.setattr(settings, "integration_secrets_key", Fernet.generate_key().decode("ascii"))
    admin = make_user(db_session, "admin")
    headers = bearer_for(admin, amr=("pwd", "otp"))
    secret_val = "super-secret-goong-token-m022"
    put_res = client.put(
        "/api/admin/integrations/routing", json={"values": {"goong_api_key": secret_val}}, headers=headers
    )
    assert put_res.status_code == 200
    assert secret_val not in put_res.text

    get_res = client.get("/api/admin/integrations", headers=headers)
    assert get_res.status_code == 200
    assert secret_val not in get_res.text
    routing_group = next(g for g in get_res.json() if g["service"] == "routing")
    goong_field = next(f for f in routing_group["fields"] if f["key"] == "goong_api_key")
    assert goong_field["configured"] is True
    assert goong_field["value"] is None


@pytest.mark.parametrize("status", ["pending", "verified"])
def test_running_an_experience_at_a_place_does_not_allow_editing_the_place(
    client, db_session, sample_experience, status
):
    guest = Provider(name="Guest Provider", status="active", verification_status="verified")
    db_session.add(guest)
    db_session.commit()
    headers = bearer_for(make_user(db_session, "provider", provider_id=guest.id))
    poi = db_session.get(POI, sample_experience.poi_id)
    before = (poi.name, poi.latitude, poi.verification_status, poi.data_revision)
    created = client.post(
        "/api/provider/experiences",
        headers=headers,
        json={
            "poi_id": poi.id,
            "title": "Lớp học thử",
            "description": "Một buổi học ngắn tại đây.",
            "primary_intent": "thủ_công",
            "intent_tags": ["thủ_công"],
            "is_hands_on": True,
            "is_indoor": True,
            "duration_min": 60,
            "price_basis": "per_person",
            "price_vnd": 100000,
        },
    )
    assert created.status_code == 201, created.text
    db_session.get(Experience, created.json()["id"]).verification_status = status
    db_session.commit()

    draft = {
        "name": "Tên bị đổi",
        "description": "",
        "district": None,
        "latitude": 10.9,
        "longitude": 106.9,
        "category": "cafe",
        "address": "1 Đường Khác",
    }
    refused = client.patch(f"/api/provider/pois/{poi.id}", json=draft, headers=headers)
    assert (refused.status_code, refused.json()["error"]["code"]) == (403, "POI_FORBIDDEN")
    db_session.refresh(poi)
    assert (poi.name, poi.latitude, poi.verification_status, poi.data_revision) == before

    own = client.post("/api/provider/pois", json=draft, headers=headers).json()["id"]
    assert client.patch(f"/api/provider/pois/{own}", json=draft, headers=headers).status_code == 200
    listed = {item["id"]: item["can_edit"] for item in client.get("/api/provider/pois", headers=headers).json()}
    assert listed == {poi.id: False, own: True}
