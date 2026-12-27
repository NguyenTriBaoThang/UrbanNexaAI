"""M0-27 Deployment security tests: env separation, HTTPS/HSTS/CORS, sandbox payment lock, and hygiene gates."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from app.core.config import Settings, settings, validate_deployment_security
from app.services.momo import MomoConfig

REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_script(rel_path: str):
    path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_environment_separation_defaults_for_dev_staging_and_prod():
    dev = Settings(_env_file=None, app_env="dev")
    staging = Settings(_env_file=None, app_env="staging")
    prod = Settings(_env_file=None, app_env="prod")

    assert dev.normalized_app_env == "development"
    assert dev.is_staging_or_prod is False
    assert dev.rate_limit_enabled is False
    assert dev.admin_mfa_required is False
    assert dev.allow_provider_access_key is True
    assert dev.payment_live_approved is False

    assert staging.normalized_app_env == "staging"
    assert staging.is_staging_or_prod is True
    assert staging.is_production is False
    assert staging.rate_limit_enabled is True
    assert staging.admin_mfa_required is True
    assert staging.allow_provider_access_key is False
    assert staging.payment_live_approved is False

    assert prod.normalized_app_env == "production"
    assert prod.is_production is True
    assert prod.rate_limit_enabled is True
    assert prod.admin_mfa_required is True
    assert prod.allow_provider_access_key is False
    assert prod.payment_live_approved is False

    for bad_env in ("staging", "production"):
        with pytest.raises(ValueError, match="Wildcard CORS"):
            Settings(_env_file=None, app_env=bad_env, cors_origins="*")


def test_hsts_header_enforced_behind_https_in_staging_and_production(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "development")
    dev_res = client.get("/health", headers={"X-Forwarded-Proto": "https"})
    assert dev_res.status_code == 200
    assert "strict-transport-security" not in dev_res.headers

    for hardened_env in ("staging", "production"):
        monkeypatch.setattr(settings, "app_env", hardened_env)
        res = client.get("/health", headers={"X-Forwarded-Proto": "https"})
        assert res.status_code == 200
        assert res.headers.get("strict-transport-security") == "max-age=31536000; includeSubDomains"


def test_payments_locked_to_sandbox_until_explicit_live_approval(client: TestClient):
    vnpay_common = {
        "_env_file": None,
        "app_env": "production",
        "vnpay_tmn_code": "TESTTMN1",
        "vnpay_hash_secret": "live-or-sandbox-secret",
        "vnpay_return_url": "https://api.urbannexa.ai/api/payments/vnpay/return",
        "vnpay_ipn_url": "https://api.urbannexa.ai/api/payments/vnpay/ipn",
    }
    unapproved_prod_vnpay = Settings(
        **vnpay_common,
        vnpay_environment="production",
        vnpay_payment_url="https://pay.vnpay.vn/vpcpay.html",
        payment_live_approved=False,
    )
    assert unapproved_prod_vnpay.vnpay_checkout_enabled is False

    sandbox_vnpay = Settings(
        **vnpay_common,
        vnpay_environment="sandbox",
        vnpay_payment_url="https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
        payment_live_approved=False,
    )
    assert sandbox_vnpay.vnpay_checkout_enabled is True

    approved_prod_vnpay = Settings(
        **vnpay_common,
        vnpay_environment="production",
        vnpay_payment_url="https://pay.vnpay.vn/vpcpay.html",
        payment_live_approved=True,
    )
    assert approved_prod_vnpay.vnpay_checkout_enabled is True

    momo_base = {
        "partner_code": "MOMO_PARTNER",
        "access_key": "access",
        "secret_key": "secret",
        "return_url": "https://api.urbannexa.ai/api/payments/momo/return",
        "ipn_url": "https://api.urbannexa.ai/api/payments/momo/ipn",
    }
    assert (
        MomoConfig(
            environment="production",
            api_url="https://payment.momo.vn/v2/gateway/api/create",
            live_approved=False,
            **momo_base,
        ).checkout_enabled
        is False
    )
    assert (
        MomoConfig(
            environment="production",
            api_url="https://payment.momo.vn/v2/gateway/api/create",
            live_approved=True,
            **momo_base,
        ).checkout_enabled
        is True
    )
    assert (
        MomoConfig(
            environment="sandbox",
            api_url="https://test-payment.momo.vn/v2/gateway/api/create",
            live_approved=False,
            **momo_base,
        ).checkout_enabled
        is True
    )

    status = client.get("/api/payments/status")
    assert status.status_code == 200
    assert status.json()["payment_live_approved"] is False


def test_validate_deployment_security_detects_unsafe_configs_and_passes_hardened():
    unsafe = Settings(
        _env_file=None,
        app_env="production",
        database_url="sqlite:///./unsafe.sqlite3",
        rate_limit_enabled=False,
        admin_mfa_required=False,
        allow_provider_access_key=True,
        auth_jwt_key_id=None,
        auth_jwt_private_key_b64=None,
        app_signing_secret=None,
        integration_secrets_key=None,
        cors_origins="http://localhost:8080",
        web_app_url="http://localhost:8080",
        portal_app_url="http://localhost:8081",
        vnpay_environment="production",
        payment_live_approved=False,
    )
    violations = validate_deployment_security(unsafe, require_https_urls=True)
    joined = "\n".join(violations)
    assert "SQLite" in joined
    assert "RATE_LIMIT_ENABLED" in joined
    assert "ADMIN_MFA_REQUIRED" in joined
    assert "ALLOW_PROVIDER_ACCESS_KEY" in joined
    assert "AUTH_JWT_KEY_ID" in joined
    assert "CORS origin" in joined
    assert "PAYMENT_LIVE_APPROVED" in joined

    hardened_staging = Settings(
        _env_file=None,
        app_env="staging",
        database_url="postgresql+psycopg://urbannexa_staging:StrongPass#2026@db:5432/urbannexa_staging",
        cors_origins="https://staging.urbannexa.ai,https://portal-staging.urbannexa.ai",
        web_app_url="https://staging.urbannexa.ai",
        portal_app_url="https://portal-staging.urbannexa.ai",
        auth_jwt_key_id="2026-12",
        auth_jwt_private_key_b64="dGVzdC1wcml2YXRlLWtleQ==",
        app_signing_secret="staging-signing-secret",
        integration_secrets_key="dGVzdC1mZXJuZXQta2V5",
        vnpay_environment="sandbox",
        momo_environment="sandbox",
        payment_live_approved=False,
    )
    assert validate_deployment_security(hardened_staging, require_https_urls=True) == []


def test_dependency_audits_run_without_dependabot_pull_requests():
    # Keep independent audits running after disabling dependency update PRs.
    workflow = (REPO_ROOT / ".github/workflows/security.yml").read_text(encoding="utf-8")
    assert "schedule:" in workflow and "cron:" in workflow
    assert "python -m pip_audit" in workflow
    assert "npm audit" in workflow
    for path in (".github/dependabot.yml", ".github/dependabot.yaml", ".github/workflows/dependabot-auto-merge.yml"):
        assert not (REPO_ROOT / path).exists()


def test_repo_deployment_templates_nginx_and_hygiene_gates_pass(monkeypatch):
    required_paths = [
        ".env.example",
        ".env.staging.example",
        ".env.production.example",
        "docker-compose.yml",
        "docker-compose.staging.yml",
        "docker-compose.prod.yml",
        "deploy/nginx/urbannexa.https.conf",
        "scripts/secret_scan.py",
        "scripts/check_deploy_safety.py",
        "scripts/backup-postgres.sh",
        "scripts/restore-postgres.sh",
        ".github/workflows/security.yml",
    ]
    for rel in required_paths:
        assert (REPO_ROOT / rel).is_file(), f"Missing M0-27 required file: {rel}"

    nginx_conf = (REPO_ROOT / "deploy/nginx/urbannexa.https.conf").read_text(encoding="utf-8")
    assert "return 301 https://$host$request_uri;" in nginx_conf
    assert "Strict-Transport-Security" in nginx_conf
    assert "X-Forwarded-Proto https" in nginx_conf

    secret_scan = _load_script("scripts/secret_scan.py")
    assert secret_scan.main() == 0

    deploy_safety = _load_script("scripts/check_deploy_safety.py")
    monkeypatch.setattr(
        "argparse.ArgumentParser.parse_args",
        lambda _self: SimpleNamespace(validate_templates=True, env_file=None),
    )
    assert deploy_safety.main() == 0
