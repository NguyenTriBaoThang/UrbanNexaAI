"""Round-trip the distributed catalog in isolated databases, never the developer's DB."""
import json
from pathlib import Path

import pytest
from sqlalchemy import text

from app.core.config import settings
from scripts.city_catalog import FIELDS, import_city


@pytest.fixture
def snapshot():
    path = Path(__file__).resolve().parents[3] / "data/portable/city-catalog.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_demo_catalog_api_and_repeat_import(client, db_session, snapshot, monkeypatch):
    monkeypatch.setattr(settings, "real_data_only", False)
    engine = db_session.get_bind()
    counts = import_city(engine, snapshot, demo=True)
    assert counts == {t: len(r) for t, r in snapshot["tables"].items()}
    assert counts["pois"] == 1087
    assert counts["admin_h3_lookup"] == 1905
    assert counts["experience_slots"] == 19929
    assert not any(import_city(engine, snapshot, demo=True).values())
    assert not db_session.execute(text("PRAGMA foreign_key_check")).all()
    assert db_session.scalar(text("SELECT COUNT(*) FROM users")) == 0
    assert db_session.scalar(text("SELECT COUNT(*) FROM evidence")) == 0
    assert db_session.scalar(text("SELECT COUNT(*) FROM pois WHERE verification_status='hidden'")) == 11
    assert not db_session.scalar(text(
        "SELECT COUNT(*) FROM experience_slots WHERE status!='tentative' OR available_reported!=0 "
        "OR confirmed_at IS NOT NULL OR expires_at IS NOT NULL"
    ))
    expected = {r["id"] for r in snapshot["tables"]["pois"] if r["verification_status"] != "hidden"}
    response = client.get("/api/pois?scope=citywide")
    assert response.status_code == 200
    assert {r["id"] for r in response.json()} == expected
    assert len(expected) == 1076
    assert db_session.scalar(text("SELECT COUNT(*) FROM pois WHERE h3_r8 IS NOT NULL AND h3_r9 IS NOT NULL")) == counts["pois"]


def test_reference_catalog_never_grants_verification(db_session, snapshot, monkeypatch):
    monkeypatch.setattr(settings, "real_data_only", True)
    engine = db_session.get_bind()
    with pytest.raises(ValueError, match="REAL_DATA_ONLY"):
        import_city(engine, snapshot, demo=True)
    import_city(engine, snapshot)
    for table in ("pois", "experiences"):
        assert not db_session.scalar(text(f"SELECT COUNT(*) FROM {table} WHERE verification_status='verified'"))
    assert not db_session.scalar(text("SELECT COUNT(*) FROM providers WHERE is_active OR portal_access_key IS NOT NULL"))
    assert not db_session.scalar(text("SELECT COUNT(*) FROM landmark_assets WHERE review_status='approved'"))


def test_reject_unknown_fields_and_rollback(db_session, snapshot, monkeypatch):
    engine = db_session.get_bind()
    assert set(snapshot["tables"]) == set(FIELDS)
    snapshot["tables"]["pois"][0]["submitted_by_provider_id"] = "forbidden"
    with pytest.raises(ValueError, match="Unexpected fields"):
        import_city(engine, snapshot)
    assert not db_session.scalar(text("SELECT COUNT(*) FROM administrative_units"))
    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(ValueError, match="Local development"):
        import_city(engine, snapshot)
