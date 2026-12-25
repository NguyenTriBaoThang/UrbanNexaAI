"""Import an insight bundle into the catalog. Each bundle is the full list: a point that is missing is withdrawn.

Run: python -m scripts.import_insights <file|-> [--dry-run] [--allow-shrink]   ("-" reads stdin)
"""

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from geoalchemy2.elements import WKTElement
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.enums import VerificationStatus
from app.db.session import SessionLocal
from app.db.spatial import geodesic_distance_meters
from app.models.entities import POI, POIAlias
from app.models.insight_entities import PlaceInsight
from app.schemas.place_insights import AREAS, InsightBundle, InsightPoint, role_category
from app.services.catalog_boundaries import normalize_vn_name
from app.services.catalog_dedup import _extract_street_number, score_poi_pair
from app.services.catalog_h3_geometry import lat_lon_to_cell

COMMUNITY = VerificationStatus.COMMUNITY.value
HIDDEN = "hidden"  # set by admins; not part of the enum
MATCH_RADIUS_M = 150.0
BRANCH_DISTANCE_M = 35.0
ATTRIBUTION = {
    "ODbL-1.0": "OpenStreetMap contributors (ODbL-1.0)",
    "CDLA-Permissive-2.0": "Overture Maps Foundation (CDLA-Permissive-2.0)",
}


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    withdrawn: int = 0
    skipped: list[str] = field(default_factory=list)


def _poi_values(point: InsightPoint) -> dict:
    return {
        "name": point.name, "description": point.summary, "district": AREAS[point.area],
        "latitude": point.lat, "longitude": point.lng,
        "h3_r8": lat_lon_to_cell(point.lat, point.lng, 8), "h3_r9": lat_lon_to_cell(point.lat, point.lng, 9),
        "category": role_category(point.roles[0]),
        "address": point.address or AREAS[point.area],  # NOT NULL column: name the area, never invent a street
        "source_attribution": ATTRIBUTION[point.position.license], "opening_hours": point.hours_osm,
    }


def _insight_values(point: InsightPoint) -> dict:
    same = ("area", "roles", "labels", "summary", "tips", "cautions", "people_count", "latest_month", "diet_note")
    return {"source_key": point.key, "position": point.position.model_dump(), "active": True} | {name: getattr(point, name) for name in same}


def _geom(point: InsightPoint) -> WKTElement:
    return WKTElement(f"POINT({point.lng} {point.lat})", srid=4326)


def _assign(entity, values: dict) -> bool:
    changed = {name: value for name, value in values.items() if getattr(entity, name) != value}
    for name, value in changed.items():
        setattr(entity, name, value)
    return bool(changed)


def _matches(db: Session, point: InsightPoint) -> list[POI]:
    """Published places within 150 m that are the same place as the point."""
    d_lat = MATCH_RADIUS_M / 111_000
    d_lng = d_lat / math.cos(math.radians(point.lat))
    nearby = db.scalars(select(POI).where(
        POI.catalog_status == "published",
        POI.latitude.between(point.lat - d_lat, point.lat + d_lat),
        POI.longitude.between(point.lng - d_lng, point.lng + d_lng),
    ))
    name, number = normalize_vn_name(point.name), _extract_street_number(point.address)
    mine = {"name": point.name, "category": role_category(point.roles[0]), "latitude": point.lat, "longitude": point.lng, "address": point.address}
    found = []
    for poi in nearby:
        distance = geodesic_distance_meters(point.lat, point.lng, poi.latitude, poi.longitude)
        other_number = _extract_street_number(poi.address)
        if distance > MATCH_RADIUS_M or (number and other_number and number != other_number and distance > BRANCH_DISTANCE_M):
            continue
        theirs = {key: getattr(poi, key) for key in ("name", "aliases", "category", "latitude", "longitude", "address")}
        same_name = name and name == normalize_vn_name(poi.name)
        if same_name or score_poi_pair(mine, theirs)["classification"] == "likely_duplicate":
            found.append(poi)
    return found


def _merged_into(db: Session, poi: POI) -> POI | None:
    return db.scalar(select(POI).join(POIAlias, POIAlias.poi_id == POI.id).where(
        POIAlias.alias_type == "merged_redirect", POIAlias.alias_value == poi.id, POIAlias.is_active,
    )) if poi.catalog_status == "archived" else None


def _update(db: Session, point: InsightPoint, row: PlaceInsight, holders: dict[str, PlaceInsight], generated_at: datetime) -> str:
    poi, values, poi_changed = db.get(POI, row.poi_id), _insight_values(point), False
    if canonical := _merged_into(db, poi):
        if canonical.id in holders or canonical.catalog_status == "archived":
            return "skipped"
        del holders[poi.id]
        holders[canonical.id] = row
        poi = canonical
        values |= {"poi_id": canonical.id, "created_poi": False}  # not the importer's place: never archive it
    else:
        ours = row.created_poi and poi.verification_status == COMMUNITY
        withdrawn_by_import = ours and not row.active
        if poi.catalog_status == "archived" and not withdrawn_by_import or row.created_poi and poi.verification_status == HIDDEN:
            return "skipped"  # an admin hid the place
        if ours:
            moved = (poi.latitude, poi.longitude) != (point.lat, point.lng)
            poi_changed = _assign(poi, _poi_values(point) | {"catalog_status": "published"})
            if moved:
                poi.geom = _geom(point)
    if not _assign(row, values) and not poi_changed:
        return "unchanged"
    row.generated_at = generated_at
    return "updated"


def _create(db: Session, point: InsightPoint, keys: set[str], holders: dict[str, PlaceInsight], generated_at: datetime) -> str:
    found = _matches(db, point)
    if len(found) > 1:
        return "skipped"
    values = _insight_values(point) | {"generated_at": generated_at, "created_poi": not found}
    if found:
        poi = found[0]
        if holder := holders.get(poi.id):
            if holder.active or holder.source_key in keys:
                return "skipped"
            _assign(holder, values)  # its old key is gone from the bundle; one row per place
            return "created"
    else:
        poi_id = str(uuid5(NAMESPACE_URL, f"insight:{point.key}"))
        if db.get(POI, poi_id):  # made for this key earlier, then merged or handed over
            return "skipped"
        poi = POI(
            id=poi_id, stable_key=f"insight:{point.key}", geom=_geom(point), verification_status=COMMUNITY,
            catalog_status="published", **_poi_values(point),
        )
        db.add(poi)
        db.flush()  # later points of the bundle must see this place
    holders[poi.id] = PlaceInsight(poi_id=poi.id, **values)
    db.add(holders[poi.id])
    return "created"


def import_bundle(db: Session, bundle: InsightBundle, *, allow_shrink: bool = False) -> ImportReport:
    """Apply the bundle to the session without committing; on any exception the caller must roll back."""
    rows = {row.source_key: row for row in db.scalars(select(PlaceInsight))}
    holders = {row.poi_id: row for row in rows.values()}
    keys = {point.key for point in bundle.points}
    active = [row for row in rows.values() if row.active]
    missing = [row for row in active if row.source_key not in keys]
    if len(missing) * 5 > len(active) and not allow_shrink:
        raise ValueError(f"Gói thiếu {len(missing)}/{len(active)} điểm đang có (quá 20%). Thêm --allow-shrink nếu đúng ý.")

    report = ImportReport()
    for point in bundle.points:
        row = rows.get(point.key)
        outcome = _update(db, point, row, holders, bundle.generated_at) if row else _create(db, point, keys, holders, bundle.generated_at)
        if outcome == "skipped":
            report.skipped.append(point.key)
        else:
            setattr(report, outcome, getattr(report, outcome) + 1)
    for row in missing:
        row.active = False
        poi = db.get(POI, row.poi_id)
        if poi.catalog_status == "archived":
            row.created_poi = False  # an admin archived it first: a returning point must not reopen it
        elif row.created_poi and poi.verification_status == COMMUNITY:
            poi.catalog_status = "archived"
    report.withdrawn = len(missing)
    db.flush()
    return report


def _describe(error: ValidationError, data) -> list[str]:
    """One line per problem: point key, field, reason. Never the rejected value."""
    def safe(part) -> str:
        return str(part) if re.fullmatch(r"[A-Za-z0-9_.:-]{1,112}", str(part)) else "?"

    lines = []
    for item in error.errors(include_input=False, include_context=False, include_url=False):
        loc, where = item["loc"], ""
        if loc[:1] == ("points",) and len(loc) > 1:
            source = data["points"][loc[1]]
            where = f"điểm {safe(source.get('key') if isinstance(source, dict) else None)} (thứ {loc[1] + 1}), "
            loc = loc[2:]
        lines.append(f"{where}{'.'.join(map(safe, loc)) or 'gói'}: {item['msg'].removeprefix('Value error, ')}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help='bundle file, or "-" for stdin')
    parser.add_argument("--dry-run", action="store_true", help="report the counts and write nothing")
    parser.add_argument("--allow-shrink", action="store_true", help="accept a bundle that drops more than 20%% of the active places")
    args = parser.parse_args(argv)

    data = None
    try:
        data = json.loads(sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes())
        bundle = InsightBundle.model_validate(data)
    except ValidationError as error:
        print("Gói bị từ chối, chưa ghi gì:", *_describe(error, data), sep="\n  ", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"Không đọc được gói: {error}", file=sys.stderr)
        return 1

    with SessionLocal() as db:  # closing without commit rolls back
        try:
            report = import_bundle(db, bundle, allow_shrink=args.allow_shrink)
            if not args.dry_run:
                db.commit()
        except SQLAlchemyError as error:  # its message carries the row values
            print(f"Lỗi cơ sở dữ liệu, chưa ghi gì: {type(error).__name__}", file=sys.stderr)
            return 1
        except ValueError as error:
            print(f"Chưa ghi gì: {error}", file=sys.stderr)
            return 1
    print(f"{'Chạy thử, chưa ghi. ' if args.dry_run else ''}Thêm {report.created}, đổi {report.updated}, "
          f"giữ nguyên {report.unchanged}, rút {report.withdrawn}, bỏ qua {len(report.skipped)}")
    if report.skipped:
        print("Bỏ qua:", ", ".join(report.skipped))
    return 0


if __name__ == "__main__":
    sys.exit(main())
