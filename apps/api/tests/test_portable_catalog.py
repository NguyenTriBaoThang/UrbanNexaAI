import json
from pathlib import Path

import pytest
from geoalchemy2.elements import WKTElement
from sqlalchemy import select, func

from app.models.entities import POI, Experience, Provider, ExperienceSlot
from app.models.trip_entities import TripPlace
from scripts.portable_catalog import export_catalog, import_catalog
from tests.conftest import add_slot


def catalog():
    return json.loads((Path(__file__).resolve().parents[3] / "data/portable/catalog.json").read_text(encoding="utf-8"))


def test_snapshot_import_is_idempotent_and_not_bookable(db_session):
    engine = db_session.get_bind()
    data = catalog()
    counts = import_catalog(engine, data)
    assert counts["pois"] == 202
    assert counts["trip_places"] == 177
    assert not any(import_catalog(engine, data).values())
    assert db_session.scalar(select(func.count()).select_from(POI)) == 202
    assert db_session.scalar(select(func.count()).select_from(TripPlace)) == 177
    assert all(not p.is_active and p.portal_access_key is None for p in db_session.scalars(select(Provider)))
    assert all(s.status == "tentative" and s.available_reported == 0 and s.confirmed_at is None
               for s in db_session.scalars(select(ExperienceSlot)))


def test_unexpected_fields_roll_back_entire_import(db_session):
    data = catalog()
    data["tables"]["pois"][0]["submitted_by_provider_id"] = "not-allowed"
    with pytest.raises(ValueError, match="Unexpected fields"):
        import_catalog(db_session.get_bind(), data)
    assert db_session.scalar(select(func.count()).select_from(Provider)) == 0


def test_export_leaves_out_visitor_stories(db_session, sample_experience):
    def add(name, **over):
        poi = POI(name=name, description=f"Lời kể {name}", latitude=10.7, longitude=106.7, category="food", address="",
                  geom=WKTElement("POINT(106.7 10.7)", srid=4326), **over)
        db_session.add(poi)
        return poi

    community = add("A", verification_status="community")
    add("B", verification_status="verified", stable_key="insight:g_1")
    add("C", verification_status="verified", stable_key="osm:1")
    slot = add_slot(db_session, sample_experience)
    db_session.add(Experience(poi=community, provider=sample_experience.provider, name="Trên điểm A", description="",
                              duration_min=60, price_basis="per_person", price_vnd=1, verification_status="simulated"))
    db_session.commit()

    text = export_catalog(db_session.get_bind())
    tables = json.loads(text)["tables"]
    assert {p["name"] for p in tables["pois"]} == {"C", sample_experience.poi.name}
    assert "Lời kể A" not in text and "Lời kể B" not in text
    assert [e["id"] for e in tables["experiences"]] == [sample_experience.id]  # no row may point at a place left out
    assert [s["id"] for s in tables["experience_slots"]] == [slot.id]
