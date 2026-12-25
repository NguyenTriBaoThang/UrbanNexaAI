"""Publish a reviewed city catalog or restore it into a fresh development database.

This is a reference dataset. Never carry over accounts, verification evidence,
seat availability, pending applications or operational booking state.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

from geoalchemy2.elements import WKTElement
from sqlalchemy import Date, DateTime, func, select

from app.core.config import settings
from app.db.base import Base
from app.db.types import UTCDateTime
from app.models import entities  # noqa: F401 - register spatial and travel tables
from scripts.portable_catalog import KEY_PATTERN

FORMAT = "urbannexa-city-reference-v1"
# Order is significant for foreign keys. The first field is the natural or primary key.
FIELDS = {
    "administrative_units": "id code name normalized_name level parent_id status valid_from valid_to source_name source_url metadata_json",
    "administrative_unit_mappings": "id old_unit_id new_unit_id mapping_version relation_type overlap_ratio effective_date",
    "administrative_boundaries": "id admin_unit_id boundary_version geom geojson bbox_min_lat bbox_min_lon bbox_max_lat bbox_max_lon crs source_name license validation_status valid_from valid_to is_active",
    "admin_h3_lookup": "id h3_cell resolution admin_unit_id boundary_version relation_type overlap_ratio eligible_for_coverage exclusion_reason",
    "providers": "id name slug description",
    "pois": (
        "id stable_key name aliases description district admin_unit_id ward_code latitude longitude "
        "h3_r8 h3_r9 boundary_version boundary_ambiguous category address source_attribution "
        "is_in_pilot_polygon image_urls opening_hours ticket_info tags is_landmark source_url details "
        "data_revision data_version structured_hours catalog_status published_version verification_status "
        "quality_score quality_version quality_breakdown"
    ),
    "poi_entrances": "id poi_id label access_type latitude longitude is_primary active allowed_modes opening_hours priority wheelchair_accessible",
    "poi_footprints": "id poi_id geom height_m levels glb_model_id source_ref",
    "poi_footprint_links": "id poi_id footprint_id relation_role floor_label",
    "landmark_assets": (
        "glb_id display_name poi_id footprint_id uri anchor_lat anchor_lon altitude_m heading_deg "
        "pitch_deg roll_deg scale_m lod_min_zoom version file_size_bytes glb_valid license source_name source_url description"
    ),
    "landmark_transform_versions": "id glb_id version_number anchor_lat anchor_lon altitude_m heading_deg pitch_deg roll_deg scale_m",
    "experiences": (
        "id poi_id provider_id name title description intent_tags is_hands_on is_indoor primary_intent "
        "weather_sensitivity duration_min price_basis price_vnd verification_status data_revision indoor"
    ),
    "experience_slots": "id experience_id start_at end_at capacity_total version",
    "trip_destinations": "slug name lat lon hubs",
    "trip_places": "ext_id destination name kind lat lon price open_hours outdoor tags raw_tags description address photo_url source",
    "site_articles": "id title slug excerpt body cover_url category published_at",
    "site_collections": "id title description place_ids sort_order",
}
DETAILS = {
    "catalog_mode", "photo_status", "osm_type", "osm_id", "osm_url", "observed_at",
    "opening_hours", "cuisine", "address_status", "open_hours",
    "wikidata", "wikipedia", "website",
}
IMAGE_FIELDS = {
    "url", "source_url", "title", "license", "license_url", "attribution", "credit_line",
    "local_url", "remote_url", "content_type", "byte_count", "sha256", "downloaded_at",
}
PRIVATE = re.compile(
    r"[\w.+-]{1,64}@[\w.-]+\.[a-z]{2,}|(?:[?&](?:key|token|signature|access_token|api_key)=)"
    r"|(?:sk-(?:proj-)?[A-Za-z0-9_-]{24,})|(?:[a-z]:[\\/](?:Users|GITHUB)[\\/])",
    re.I,
)
PHONE = re.compile(r"(?<!\w)(?:\+84|0)(?:[ .-]*\d){9,10}(?!\w)")


def _public_details(details):
    result = {k: v for k, v in (details or {}).items() if k in DETAILS}
    if (details or {}).get("images"):
        result["images"] = [
            {k: v for k, v in image.items() if k in IMAGE_FIELDS}
            for image in details["images"]
        ]
    return result


def _iso(value):
    if isinstance(value, datetime) and value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _export_rows(conn, name, fields, condition):
    table = Base.metadata.tables[name]
    columns = [table.c[f] for f in fields]
    if "geom" in fields and conn.dialect.name == "postgresql":
        columns[fields.index("geom")] = func.ST_AsText(table.c.geom).label("geom")
    stmt = select(*columns).order_by(columns[0])
    if condition is not None:
        stmt = stmt.where(condition)
    rows = [dict(row) for row in conn.execute(stmt).mappings()]
    return rows


def export_city(engine):
    # Only previously distributed demo records may remain in the hidden set.
    legacy_file = Path(__file__).resolve().parents[3] / "data/portable/catalog.json"
    old = json.loads(legacy_file.read_text(encoding="utf-8"))["tables"]
    known_pois = {(p["name"], p["latitude"], p["longitude"]) for p in old["pois"]}
    known_activities = {(e["name"], e["price_vnd"]) for e in old["experiences"]}
    tables = {}
    with engine.connect() as conn:
        if conn.dialect.name == "sqlite":
            conn.exec_driver_sql("BEGIN")
        else:
            conn = conn.execution_options(isolation_level="REPEATABLE READ")
        for name, spec in FIELDS.items():
            table = Base.metadata.tables[name]
            cols = spec.split()
            rules = {
                "site_articles": lambda c: c.status == "published",
                "site_collections": lambda c: c.is_active.is_(True),
                "landmark_assets": lambda c: c.review_status == "approved",
                "poi_entrances": lambda c: c.deleted_at.is_(None),
                "pois": lambda c: (c.catalog_status == "published") & c.verification_status.in_(["verified", "hidden"]),
                "experiences": lambda c: c.verification_status.in_(["verified", "hidden"]),
                "providers": lambda c: c.verification_status.in_(["verified", "hidden"]),
            }
            rows = _export_rows(conn, name, cols, rules[name](table.c) if name in rules else None)
            if name == "pois":
                rows = [r for r in rows if r["verification_status"] == "verified"
                        or (r["name"], r["latitude"], r["longitude"]) in known_pois]
                for row in rows:
                    row["details"] = _public_details(row["details"])
                    row["description"] = PHONE.sub("[redacted]", row["description"])
            if name == "experiences":
                rows = [r for r in rows if r["verification_status"] == "verified"
                        or (r["name"], r["price_vnd"]) in known_activities]
            tables[name] = rows

    def keep_children(name, parent, field, key="id", optional=False):
        keys = {p[key] for p in tables[parent]}
        tables[name] = [r for r in tables[name] if r[field] in keys or (optional and r[field] is None)]

    for name in ("poi_entrances", "poi_footprints", "poi_footprint_links", "experiences"):
        keep_children(name, "pois", "poi_id")
    keep_children("poi_footprint_links", "poi_footprints", "footprint_id")
    keep_children("landmark_assets", "pois", "poi_id", optional=True)
    keep_children("landmark_assets", "poi_footprints", "footprint_id", optional=True)
    keep_children("landmark_transform_versions", "landmark_assets", "glb_id", "glb_id")
    keep_children("experiences", "providers", "provider_id")
    keep_children("providers", "experiences", "id", "provider_id")
    keep_children("experience_slots", "experiences", "experience_id")
    # One object per line keeps changes reviewable even for the slot archive.
    chunks = []
    for name, rows in tables.items():
        lines = [json.dumps(r, ensure_ascii=False, default=_iso, allow_nan=False) for r in rows]
        chunks.append(f'    "{name}": [\n' + ",\n".join("      " + line for line in lines) + "\n    ]")
    result = '{"format": "' + FORMAT + '", "tables": {\n' + ",\n".join(chunks) + "\n  }\n}\n"
    if KEY_PATTERN.search(result) or PRIVATE.search(result):
        raise ValueError("Possible credential or private data. Review before exporting.")
    return result


def _restore_row(name, table, raw, demo):
    row = dict(raw)
    for field, value in row.items():
        if value is None:
            continue
        kind = table.c[field].type
        if isinstance(kind, (DateTime, UTCDateTime)):
            row[field] = datetime.fromisoformat(value)
        elif isinstance(kind, Date):
            row[field] = date.fromisoformat(value)
        elif field == "geom":
            row[field] = WKTElement(value, srid=4326)
    if name in {"pois", "poi_entrances"}:
        row["geom"] = WKTElement(f"POINT({row['longitude']} {row['latitude']})", srid=4326)
    if name == "pois":
        row["details"] = _public_details(row["details"])
    if name in {"pois", "experiences"} and row["verification_status"] != "hidden":
        row["verification_status"] = "simulated" if demo else "unverified"
    if name == "providers":
        row.update(is_active=demo, status="simulated" if demo else "inactive",
                   verification_status="simulated" if demo else "pending")
    if name == "experience_slots":
        row.update(status="tentative", available_reported=0, confirmed_at=None, expires_at=None)
    if name == "landmark_assets":
        row["review_status"] = "draft"
    if name == "site_articles":
        row["status"] = "published" if demo else "draft"
    if name == "site_collections":
        row["is_active"] = demo
    return row


def import_city(engine, data, *, demo=False):
    """Restore into an empty local catalog. Leave existing records untouched."""
    if settings.app_env.lower() not in {"development", "test"} or (demo and settings.real_data_only):
        raise ValueError("Local development only. Demo mode requires REAL_DATA_ONLY=false.")
    if data.get("format") != FORMAT or set(data.get("tables", {})) != set(FIELDS):
        raise ValueError("Unsupported city catalog")
    tables = data["tables"]
    counts = {}
    with engine.begin() as conn:
        if conn.dialect.name == "sqlite":
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
        for name, spec in FIELDS.items():
            table = Base.metadata.tables[name]
            fields = spec.split()
            ids = set()
            for raw in tables[name]:
                if set(raw) != set(fields):
                    raise ValueError(f"Unexpected fields in {name}")
                key = raw[fields[0]]
                if key in ids:
                    raise ValueError(f"Duplicate key in {name}")
                ids.add(key)
            existing = set(conn.scalars(select(table.c[fields[0]])))
            if existing:
                if existing != ids:
                    raise ValueError(f"Use a fresh database. Existing records found in {name}.")
                counts[name] = 0
                continue
            rows = [_restore_row(name, table, r, demo) for r in tables[name]]
            counts[name] = len(rows)
            if name == "administrative_units":
                # Parent administrative units must exist before child inserts.
                inserted = set()
                while rows:
                    ready = [r for r in rows if r["parent_id"] is None or r["parent_id"] in inserted]
                    if not ready:
                        raise ValueError("Broken administrative hierarchy")
                    conn.execute(table.insert(), ready)
                    inserted.update(r["id"] for r in ready)
                    rows = [r for r in rows if r["id"] not in inserted]
            else:
                for start in range(0, len(rows), 500):
                    conn.execute(table.insert(), rows[start:start + 500])
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["export", "import"])
    parser.add_argument("file", type=Path)
    parser.add_argument("--demo", action="store_true", help="Show simulated POIs on an isolated development database")
    args = parser.parse_args()
    from app.db.session import engine
    if args.action == "export":
        result = export_city(engine)
        with args.file.open("x", encoding="utf-8", newline="\n") as out:
            out.write(result)
        print("Exported reference data. Review text, media rights and source attribution before publishing.")
    else:
        data = json.loads(args.file.read_text(encoding="utf-8"))
        print(json.dumps(import_city(engine, data, demo=args.demo)))


if __name__ == "__main__":
    main()
