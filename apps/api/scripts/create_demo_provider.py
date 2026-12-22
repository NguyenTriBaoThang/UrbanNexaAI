"""Provision only the local partner login, without seeding travel data."""

from datetime import datetime, timezone

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import hash_password, verify_password
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.entities import Provider, User
from app.schemas.auth import RegisterRequest

DEMO_SLUG = "urbannexa-demo-partner"


def create_demo_provider(db: Session) -> bool:
    if settings.app_env.lower() != "development":
        raise RuntimeError("Demo partner provisioning requires APP_ENV=development")
    if not settings.demo_provider_password:
        raise RuntimeError("Set DEMO_PROVIDER_PASSWORD in the local .env")
    try:
        account = RegisterRequest(
            email=settings.demo_provider_email,
            display_name="Đối tác Demo",
            password=settings.demo_provider_password,
        )
    except ValidationError:
        raise RuntimeError("Invalid demo partner email or password in the local .env") from None
    existing = db.scalar(select(User).where(User.email == account.email))
    provider = db.scalar(select(Provider).where(Provider.slug == DEMO_SLUG))
    if existing or provider:
        if (
            existing and provider
            and existing.role == "provider"
            and existing.provider_id == provider.id
            and existing.is_active and provider.is_active
            and verify_password(account.password, existing.password_hash).valid
        ):
            return False
        raise RuntimeError("Email or partner profile already in use. No account was changed.")

    provider = Provider(
        name="UrbanNexaAI · Đối tác Demo",
        slug=DEMO_SLUG,
        verification_status="simulated",
        contact_email=account.email,
    )
    db.add(provider)
    db.flush()
    db.add(User(
        email=account.email,
        display_name=account.display_name,
        password_hash=hash_password(account.password),
        role="provider",
        provider_id=provider.id,
        email_verified_at=datetime.now(timezone.utc),
    ))
    db.commit()
    return True


if __name__ == "__main__":
    with SessionLocal() as session:
        created = create_demo_provider(session)
        print("Local partner created." if created else "Local partner already configured.")
