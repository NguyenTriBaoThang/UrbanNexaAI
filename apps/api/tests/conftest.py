from collections.abc import Callable, Generator
from datetime import datetime, timedelta, timezone
from functools import partial
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("ADMIN_API_KEY", "test-admin-key")  # left set on purpose: a configured legacy key must grant nothing
os.environ.setdefault("ROUTING_PROVIDER", "mock")
# Authentication needs an RS256 key in every environment, tests included: generate a throwaway pair per run.
from app.auth import generate_rsa_keypair

_test_private_key, _ = generate_rsa_keypair(bits=2048)
os.environ.setdefault("AUTH_JWT_KEY_ID", "test-key")
os.environ.setdefault("AUTH_JWT_PRIVATE_KEY_B64", _test_private_key)
from geoalchemy2.elements import WKTElement

from app.db.base import Base
from app.services.rbac_service import sync_catalog
from app.db.session import get_db
from app.main import app
from app.models.entities import Evidence, Experience, ExperienceSlot, POI, Provider
from app.core.config import settings
from app.services.evidence_service import REQUIRED_FIELDS, TARGET_MODELS, target_revision

# Keep simulation available only to explicit legacy fixtures; runtime defaults to real-only.
settings.real_data_only = False
settings.llm_fallback_enabled = True


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as session:
        sync_catalog(session)  # roles, permissions and the default grants
        yield session
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def _reset_routing_state() -> Generator[None, None, None]:
    from app.services.routing_cache import routing_cache
    from app.services.routing_registry import reset_routing_runtime_state

    routing_cache.clear()
    reset_routing_runtime_state()
    yield
    routing_cache.clear()
    reset_routing_runtime_state()


@pytest.fixture
def sample_experience(db_session: Session) -> Experience:
    provider = Provider(name="Demo provider", status="simulated")
    poi = POI(name="Demo craft point", description="Synthetic", district="District 1", latitude=10.775, longitude=106.7, geom=WKTElement("POINT(106.7 10.775)", srid=4326), category="handicraft", address="Demo address", verification_status="simulated")
    experience = Experience(
        poi=poi, provider=provider, name="Paper workshop", description="Simulated workshop",
        intent_tags=["handicraft", "hands_on"], duration_min=60, indoor=True,
        price_basis="per_person", price_vnd=100_000, verification_status="simulated",
    )
    db_session.add(experience)
    db_session.flush()
    return experience


def add_evidence(db_session: Session, target: POI | Experience | ExperienceSlot, *extra_fields: str, **values) -> Evidence:
    """Add an approved, unexpired source that covers every required field of a place, an experience or a slot."""
    now = datetime.now(timezone.utc)
    kind = next(name for name, model in TARGET_MODELS.items() if isinstance(target, model))
    row = Evidence(**{
        "source_uri": "https://example.org/source", "source_type": "official_website", "target_type": kind, "target_id": target.id,
        "target_revision": target_revision(kind, target), "fields_covered": sorted(REQUIRED_FIELDS[kind] | set(extra_fields)),
        "verification_status": "verified", "observed_at": now - timedelta(days=2), "expires_at": now + timedelta(days=30),
    } | values)
    db_session.add(row)
    db_session.commit()
    return row


@pytest.fixture
def evidence_for(db_session: Session) -> Callable[..., Evidence]:
    return partial(add_evidence, db_session)


def add_slot(db_session: Session, experience: Experience, start: str = "2030-10-01T02:00:00+00:00", available: int | None = 4, status: str = "available") -> ExperienceSlot:
    start_at = datetime.fromisoformat(start)
    slot = ExperienceSlot(
        experience_id=experience.id, start_at=start_at,
        end_at=start_at.replace(hour=start_at.hour + 1), capacity_total=10,
        available_reported=available, status=status,
    )
    db_session.add(slot)
    db_session.commit()
    return slot
