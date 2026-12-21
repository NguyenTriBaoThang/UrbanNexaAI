"""M0-20 canonical frame schema contract, legacy bridge, DDL, and fixture tests."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from geoalchemy2.admin import select_dialect
from geoalchemy2.elements import WKTElement
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError

from app.db.spatial import MultiPolygonGeometry, PointGeography, PointGeometry
from app.models.entities import (
    POI,
    Experience,
    ExperienceSlot,
    Itinerary,
    ItineraryLeg,
    ItineraryStop,
    ItineraryVersion,
    POIEntrance,
    POIFootprint,
    Provider,
)

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parents[1]
FRAME_FIXTURE_PATH = REPO_ROOT / "docs" / "contracts" / "fixtures" / "m0_frame_schema_fixtures.json"
FRAME_DDL_PATH = REPO_ROOT / "docs" / "schema" / "frame_ddl.sql"


def test_frame_ddl_and_postgres_dialect_alignment():
    ddl = FRAME_DDL_PATH.read_text(encoding="utf-8")
    for expected_token in (
        "stable_key",
        "h3_r9",
        "data_version",
        "network_version",
        "poi_entrances",
        "poi_footprints",
        "itinerary_legs",
        "stop_type",
        "entrance_id",
        "ck_itinerary_stops_slot_required",
        "M1 owns",
    ):
        assert expected_token in ddl

    pg_dialect = postgresql.dialect()
    assert POIEntrance.__table__.c.geom.type.compile(dialect=pg_dialect).upper() == "GEOMETRY(POINT,4326)"
    assert POIFootprint.__table__.c.geom.type.compile(dialect=pg_dialect).upper() == "GEOMETRY(MULTIPOLYGON,4326)"

    class _FakePostgresBind:
        dialect = pg_dialect

        def execute(self, _stmt):
            raise AssertionError("Typmod PostGIS columns with spatial_index=False must not execute AddGeometryColumn")

    fake_pg = _FakePostgresBind()
    pg_admin = select_dialect("postgresql")
    tmp_meta = sa.MetaData()
    for idx, spatial_type in enumerate((PointGeometry(), PointGeography(), MultiPolygonGeometry())):
        tmp_tbl = sa.Table(f"tmp_spatial_{idx}", tmp_meta, sa.Column("geom", spatial_type, nullable=False))
        pg_admin.before_create(tmp_tbl, fake_pg)
        pg_admin.after_create(tmp_tbl, fake_pg)
        pg_admin.before_drop(tmp_tbl, fake_pg)
        pg_admin.after_drop(tmp_tbl, fake_pg)


def test_frame_fixture_roundtrip_and_legacy_bridge(db_session):
    fixture = json.loads(FRAME_FIXTURE_PATH.read_text(encoding="utf-8"))

    prov_data = fixture["provider"]
    provider = Provider(
        id=prov_data["id"],
        name=prov_data["name"],
        slug=prov_data["slug"],
        status=prov_data["status"],
        verification_status=prov_data["verification_status"],
    )
    db_session.add(provider)

    for poi_data in fixture["pois"]:
        db_session.add(
            POI(
                id=poi_data["id"],
                stable_key=poi_data["stable_key"],
                name=poi_data["name"],
                description=poi_data["description"],
                district=poi_data["district"],
                latitude=poi_data["latitude"],
                longitude=poi_data["longitude"],
                geom=WKTElement(poi_data["geom_wkt"], srid=4326),
                h3_r9=poi_data["h3_r9"],
                category=poi_data["category"],
                address=poi_data["address"],
                is_in_pilot_polygon=poi_data["is_in_pilot_polygon"],
                is_landmark=poi_data["is_landmark"],
                verification_status=poi_data["verification_status"],
                data_revision=poi_data["data_revision"],
                data_version=poi_data["data_version"],
            )
        )

    for ent in fixture["poi_entrances"]:
        db_session.add(
            POIEntrance(
                id=ent["id"],
                poi_id=ent["poi_id"],
                label=ent["label"],
                access_type=ent["access_type"],
                latitude=ent["latitude"],
                longitude=ent["longitude"],
                geom=WKTElement(ent["geom_wkt"], srid=4326),
                is_primary=ent["is_primary"],
                active=ent["active"],
            )
        )

    for fp in fixture["poi_footprints"]:
        db_session.add(
            POIFootprint(
                id=fp["id"],
                poi_id=fp["poi_id"],
                geom=WKTElement(fp["geom_wkt"], srid=4326),
                height_m=fp["height_m"],
                levels=fp["levels"],
                glb_model_id=fp["glb_model_id"],
                source_ref=fp["source_ref"],
            )
        )

    exp_data = fixture["experience"]
    db_session.add(
        Experience(
            id=exp_data["id"],
            poi_id=exp_data["poi_id"],
            provider_id=exp_data["provider_id"],
            name=exp_data["name"],
            title=exp_data["title"],
            intent_tags=exp_data["intent_tags"],
            duration_min=exp_data["duration_min"],
            indoor=exp_data["indoor"],
            is_indoor=exp_data["is_indoor"],
            price_basis=exp_data["price_basis"],
            price_vnd=exp_data["price_vnd"],
            verification_status=exp_data["verification_status"],
        )
    )

    slot_data = fixture["slot"]
    db_session.add(
        ExperienceSlot(
            id=slot_data["id"],
            experience_id=slot_data["experience_id"],
            start_at=datetime.fromisoformat(slot_data["start_at"]),
            end_at=datetime.fromisoformat(slot_data["end_at"]),
            capacity_total=slot_data["capacity_total"],
            available_reported=slot_data["available_reported"],
            status=slot_data["status"],
            version=slot_data["version"],
        )
    )

    itin_data = fixture["itinerary"]
    itinerary = Itinerary(
        id=itin_data["id"],
        city=itin_data["city"],
        group_size=itin_data["group_size"],
        budget_vnd=itin_data["budget_vnd"],
        travel_mode=itin_data["travel_mode"],
        version=itin_data["version"],
        current_version=itin_data["current_version"],
        data_version=itin_data["data_version"],
        network_version=itin_data["network_version"],
        start_at=datetime.fromisoformat(itin_data["start_at"]),
        end_at=datetime.fromisoformat(itin_data["end_at"]),
        status=itin_data["status"],
        estimated_cost_vnd=itin_data["estimated_cost_vnd"],
        data_mode=itin_data["data_mode"],
    )
    db_session.add(itinerary)
    db_session.add(
        ItineraryVersion(
            itinerary_id=itinerary.id,
            version_number=1,
            stops_snapshot=[],
            total_cost_vnd=itin_data["estimated_cost_vnd"],
            total_travel_time_s=660,
            data_version=itin_data["data_version"],
            network_version=itin_data["network_version"],
        )
    )

    for stop_data in fixture["itinerary_stops"]:
        db_session.add(
            ItineraryStop(
                id=stop_data["id"],
                itinerary_id=stop_data["itinerary_id"],
                stop_type=stop_data["stop_type"],
                experience_id=stop_data["experience_id"],
                slot_id=stop_data["slot_id"],
                poi_id=stop_data["poi_id"],
                entrance_id=stop_data["entrance_id"],
                stop_order=stop_data["stop_order"],
                position=stop_data["position"],
                arrival_at=datetime.fromisoformat(stop_data["arrival_at"]),
                start_at=datetime.fromisoformat(stop_data["start_at"]),
                end_at=datetime.fromisoformat(stop_data["end_at"]),
                departure_at=datetime.fromisoformat(stop_data["departure_at"]),
                wait_duration_min=stop_data["wait_duration_min"],
                activity_duration_min=stop_data["activity_duration_min"],
                cost_vnd=stop_data["cost_vnd"],
                status=stop_data["status"],
                is_locked=stop_data["is_locked"],
                locked=stop_data["locked"],
            )
        )

    for leg_data in fixture["itinerary_legs"]:
        db_session.add(
            ItineraryLeg(
                id=leg_data["id"],
                itinerary_id=leg_data["itinerary_id"],
                itinerary_version=leg_data["itinerary_version"],
                leg_order=leg_data["leg_order"],
                from_stop_id=leg_data["from_stop_id"],
                to_stop_id=leg_data["to_stop_id"],
                from_entrance_id=leg_data["from_entrance_id"],
                to_entrance_id=leg_data["to_entrance_id"],
                travel_mode=leg_data["travel_mode"],
                departure_at=datetime.fromisoformat(leg_data["departure_at"]),
                distance_m=leg_data["distance_m"],
                duration_s=leg_data["duration_s"],
                status=leg_data["status"],
                polyline=leg_data["polyline"],
                data_version=leg_data["data_version"],
                network_version=leg_data["network_version"],
            )
        )

    db_session.commit()

    loaded = db_session.get(Itinerary, "itin-pilot-sample-v1")
    assert loaded is not None
    assert loaded.version == 1 and loaded.current_version == 1
    assert loaded.data_version == "hcmc-pilot-2026.12"
    assert loaded.network_version == "goong-hcmc-2026.12"
    assert len(loaded.stops) == 2
    assert loaded.stops[0].stop_type == "experience_slot" and loaded.stops[0].slot_id == "slot-ben-thanh-0900"
    assert loaded.stops[1].stop_type == "poi_visit" and loaded.stops[1].slot_id is None
    assert loaded.stops[1].entrance is not None and loaded.stops[1].entrance.id == "ent-tan-dinh-main"
    assert len(loaded.legs) == 1 and loaded.legs[0].distance_m == 2540 and loaded.legs[0].duration_s == 660


def test_experience_slot_requires_non_null_slot_and_experience(db_session, sample_experience):
    now = datetime.fromisoformat("2030-10-18T02:00:00+00:00")
    itinerary = Itinerary(
        group_size=2,
        budget_vnd=500000,
        start_at=now,
        end_at=now.replace(hour=5),
        status="draft",
    )
    db_session.add(itinerary)
    db_session.flush()

    bad_stop = ItineraryStop(
        itinerary_id=itinerary.id,
        stop_type="experience_slot",
        experience_id=sample_experience.id,
        slot_id=None,
        poi_id=sample_experience.poi_id,
        stop_order=1,
        position=1,
        arrival_at=now,
        start_at=now,
        end_at=now.replace(hour=3),
        departure_at=now.replace(hour=3),
        cost_vnd=0,
    )
    db_session.add(bad_stop)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
