"""Local development must support the two UIs in the same browser."""

import secrets

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import User
from app.models.m3_entities import ChatConversation
from app.schemas.m3_chat import ExtractedSlots
from app.services.m3.session_store import get_or_create_conversation, update_conversation_state
from scripts.create_demo_provider import create_demo_provider


@pytest.fixture
def partner_login(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "demo_provider_email", "partner@example.test")
    monkeypatch.setattr(settings, "demo_provider_password", secrets.token_urlsafe(20))
    return {"email": settings.demo_provider_email, "password": settings.demo_provider_password}


@pytest.mark.parametrize("host,port", [("127.0.0.1", 8081), ("localhost", 8181)])
def test_separate_sessions_in_one_browser(client, db_session, monkeypatch, partner_login, host, port):
    web = f"http://{host}:8080/api/auth"
    portal = f"http://{host}:{port}"
    monkeypatch.setattr(settings, "portal_app_url", f"http://localhost:{port}")
    assert create_demo_provider(db_session)
    assert not create_demo_provider(db_session)
    traveler = {"email": "guest@example.test", "password": secrets.token_urlsafe(20), "display_name": "Guest"}
    assert client.post(f"{web}/register", json=traveler).is_success
    auth = portal + "/api/auth"
    assert client.get(f"{auth}/me").status_code == 401
    login = client.post(f"{auth}/login", json=partner_login, headers={"Origin": portal})
    assert login.status_code == 200
    assert login.json()["role"] == "provider"
    profile = client.get(portal + "/api/provider/me").json()
    assert profile["id"] == login.json()["provider_id"]
    assert profile["verification_status"] == "simulated"
    assert client.post(f"{auth}/refresh", headers={"Origin": portal}).json()["role"] == "provider"
    assert client.post(f"{web}/refresh").json()["role"] == "traveler"
    assert client.post(f"{auth}/logout", headers={"Origin": portal}).status_code == 204
    assert client.get(f"{auth}/me").status_code == 401
    assert client.get(f"{web}/me").json()["role"] == "traveler"
    assert client.post(f"{auth}/login", json=partner_login).status_code == 200
    assert client.post(f"{web}/logout").status_code == 204
    assert client.get(f"{web}/me").status_code == 401
    assert client.post(f"{auth}/logout", headers={"Origin": "https://unexpected.invalid"}).status_code == 403
    assert client.get(f"{auth}/me").json()["role"] == "provider"


def test_demo_provisioning_protects_existing_accounts(db_session, monkeypatch, partner_login):
    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(RuntimeError, match="development"):
        create_demo_provider(db_session)
    monkeypatch.setattr(settings, "app_env", "development")
    assert create_demo_provider(db_session)
    before = db_session.scalar(select(User.password_hash).where(User.email == partner_login["email"]))
    monkeypatch.setattr(settings, "demo_provider_password", secrets.token_urlsafe(20))
    with pytest.raises(RuntimeError, match="already in use"):
        create_demo_provider(db_session)
    assert db_session.scalar(select(User.password_hash).where(User.email == partner_login["email"])) == before


def test_chat_does_not_hold_sqlite_write_lock_while_waiting_for_tools(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'chat.db'}", connect_args={"timeout": 0})
    try:
        ChatConversation.__table__.create(engine)
        with Session(engine, expire_on_commit=False) as db:
            conversation_id = None
            for _ in range(2):
                chat = get_or_create_conversation(db, conversation_id=conversation_id, user=None)
                db.flush()
                # A separate request (e.g. login) needs to write during this window.
                with engine.connect() as other:
                    other.exec_driver_sql("BEGIN IMMEDIATE")
                    other.rollback()
                update_conversation_state(
                    db, chat, slots=ExtractedSlots(), structured_request_dict=None,
                    user_message="Hello", assistant_reply="Hi",
                )
                conversation_id = chat.id
                db.expunge_all()
            assert len(db.get(ChatConversation, conversation_id).turns) == 4
    finally:
        engine.dispose()
