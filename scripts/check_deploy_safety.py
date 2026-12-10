"""Validate deployment environment telemetry & safety (M0-27)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.core.config import Settings, validate_deployment_security  # noqa: E402


def _parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        values[key.strip().lower()] = val.strip().strip('"').strip("'")
    return values


def _check_template(path: Path, expected_env: str) -> list[str]:
    values = _parse_env_file(path)
    issues: list[str] = []
    if values.get("app_env", "").lower() != expected_env:
        issues.append(f"{path.name}: APP_ENV must be '{expected_env}'.")
    if "<CHANGE_ME" in values.get("database_url", ""):
        values["database_url"] = (
            f"postgresql+psycopg://urbannexa_{expected_env}:strong-pass@db:5432/urbannexa_{expected_env}"
        )
    values.setdefault("auth_jwt_key_id", "template-kid")
    if not values.get("auth_jwt_key_id"):
        values["auth_jwt_key_id"] = "template-kid"
    if not values.get("auth_jwt_private_key_b64"):
        values["auth_jwt_private_key_b64"] = "template-b64"
    if not values.get("app_signing_secret"):
        values["app_signing_secret"] = "template-signing-secret"
    if not values.get("integration_secrets_key"):
        values["integration_secrets_key"] = "template-fernet-key"

    cfg = Settings(_env_file=None, **values)
    issues.extend(f"{path.name}: {msg}" for msg in validate_deployment_security(cfg, require_https_urls=True))
    return issues


def _check_compose_payment_defaults() -> list[str]:
    issues: list[str] = []
    for name, expected_env in (
        ("docker-compose.staging.yml", "staging"),
        ("docker-compose.prod.yml", "production"),
    ):
        data = yaml.safe_load((REPO_ROOT / name).read_text(encoding="utf-8"))
        api_env = data.get("services", {}).get("api", {}).get("environment", {})
        if api_env.get("APP_ENV") != expected_env:
            issues.append(f"{name}: services.api.environment.APP_ENV must be '{expected_env}'.")
        vnpay_default = str(api_env.get("VNPAY_ENVIRONMENT", ""))
        momo_default = str(api_env.get("MOMO_ENVIRONMENT", ""))
        approved_default = str(api_env.get("PAYMENT_LIVE_APPROVED", "")).lower()
        if "sandbox" not in vnpay_default:
            issues.append(f"{name}: VNPAY_ENVIRONMENT must default to sandbox until approved.")
        if "sandbox" not in momo_default:
            issues.append(f"{name}: MOMO_ENVIRONMENT must default to sandbox until approved.")
        if "false" not in approved_default:
            issues.append(f"{name}: PAYMENT_LIVE_APPROVED must default to false.")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate UrbanNexaAI deployment security posture.")
    parser.add_argument(
        "--validate-templates",
        action="store_true",
        help="Validate tracked env templates and compose files.",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        help="Validate a concrete env file without printing secret values.",
    )
    args = parser.parse_args()

    errors: list[str] = []
    if args.validate_templates or not args.env_file:
        for tpl, env in (
            (".env.staging.example", "staging"),
            (".env.production.example", "production"),
        ):
            path = REPO_ROOT / tpl
            if not path.is_file():
                errors.append(f"Missing required environment template: {tpl}")
            else:
                errors.extend(_check_template(path, env))
        errors.extend(_check_compose_payment_defaults())

    if args.env_file:
        raw = _parse_env_file(args.env_file)
        if "<CHANGE_ME" in raw.get("database_url", ""):
            errors.append(f"{args.env_file}: placeholder database password detected.")
        cfg = Settings(_env_file=None, **raw)
        errors.extend(validate_deployment_security(cfg, require_https_urls=True))

    if errors:
        for err in errors:
            print(f"[DEPLOY-SAFETY-FAIL] {err}")
        return 1
    print("Deployment safety check passed (env separation, HTTPS/CORS, sandbox payment).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
