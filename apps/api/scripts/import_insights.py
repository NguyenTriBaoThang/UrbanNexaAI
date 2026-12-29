"""Import an insight bundle into the catalog. Each bundle is the full list: a point that is missing is withdrawn.

Run: python -m scripts.import_insights <file|-> [--dry-run] [--allow-shrink] [--allow-older]   ("-" reads stdin)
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

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.enums import VerificationStatus
from app.db.session import SessionLocal
from app.db.spatial import geodesic_distance_meters
from app.db.types import to_local_datetime
from app.models.entities import POI, POIAlias
from app.models.insight_entities import PlaceInsight
from app.schemas.place_insights import AREAS, ROLE_CATEGORY, InsightBundle, InsightPoint
from app.services.catalog_boundaries import assign_point_to_admin_unit, normalize_vn_name
from app.services.catalog_dedup import _extract_street_number, score_poi_pair
from app.services.catalog_h3_geometry import spatial_columns
from app.services.evidence_service import REQUIRED_FIELDS, current_verified_evidence, proven_fields

COMMUNITY = VerificationStatus.COMMUNITY.value
HIDDEN = "hidden"  # set by admins; not part of the enum
MATCH_RADIUS_M = 150.0
BRANCH_DISTANCE_M = 35.0
IMPORT_LOCK = 35_000_035  # any fixed number, shared by the commands that match places
ATTRIBUTION = {
    "ODbL-1.0": "OpenStreetMap contributors (ODbL-1.0)",
    "CDLA-Permissive-2.0": "Overture Maps Foundation (CDLA-Permissive-2.0)",
}


class Skip(Exception):
    """The point is left out; the message is the reason shown to the operator."""


HIDDEN_BY_ADMIN = "quản trị viên đã ẩn địa điểm"


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    withdrawn: int = 0
    reasons: dict[str, str] = field(default_factory=dict)  # skipped key -> why

    @property
    def skipped(self) -> list[str]:
        return list(self.reasons)


def _poi_values(point: InsightPoint) -> dict:
    return {
        "name": point.name, "description": point.summary or "", "district": AREAS[point.area],
        "latitude": point.lat, "longitude": point.lng, "category": ROLE_CATEGORY[point.roles[0]],
        "address": point.address or AREAS[point.area],  # NOT NULL column: name the area, never invent a street
        "source_attribution": ATTRIBUTION[point.position.license], "opening_hours": point.hours_osm,
    }


def _insight_values(point: InsightPoint) -> dict:
    same = ("area", "roles", "labels", "summary", "tips", "cautions", "people_count", "latest_month", "diet_note",
            "keywords", "outdoor")
    return {
        "source_key": point.key, "position": point.position.model_dump(), "active": True,
    } | {name: getattr(point, name) for name in same}


def _assign(entity, values: dict) -> bool:
    changed = {name: value for name, value in values.items() if getattr(entity, name) != value}
    for name, value in changed.items():
        setattr(entity, name, value)
    return bool(changed)


def _update_poi(db: Session, poi: POI, last: dict, new: dict) -> dict:
    """Write the columns still holding the last imported value; the rest are an admin's edits. Position moves as one.
    A column that a current approved source covers is not the importer's either, even while it holds the same value.

    Returns the values to remember: only written columns advance, so an admin's edit still differs next time.
    """
    sourced = proven_fields(poi, current_verified_evidence(db, "poi", poi.id, poi.data_revision))

    def untouched(name: str) -> bool:
        group = ("latitude", "longitude") if name in ("latitude", "longitude") else (name,)
        return all(item not in sourced and item in last and getattr(poi, item) == last[item] for item in group)

    values = {name: value for name, value in new.items() if untouched(name)}
    changed = {name for name, value in values.items() if getattr(poi, name) != value}
    _assign(poi, values)
    if changed & {"latitude", "longitude"}:
        unit = assign_point_to_admin_unit(db, poi.latitude, poi.longitude)
        for name, value in spatial_columns(poi.latitude, poi.longitude).items():
            setattr(poi, name, value)
        for name in ("admin_unit_id", "ward_code", "boundary_version", "boundary_ambiguous"):
            setattr(poi, name, getattr(unit, name))
    if changed & REQUIRED_FIELDS["poi"]:
        poi.data_revision += 1  # earlier evidence no longer describes this place
    return last | values


def merged_into(db: Session, poi: POI) -> POI | None:
    return db.scalar(select(POI).join(POIAlias, POIAlias.poi_id == POI.id).where(
        POIAlias.alias_type == "merged_redirect", POIAlias.alias_value == poi.id, POIAlias.is_active,
    )) if poi.catalog_status == "archived" else None


def _keep_identity(row: PlaceInsight) -> None:
    """The story now comes from a place an admin merged away: the kept place takes its text, never its name or position."""
    row.poi_values = {name: value for name, value in row.poi_values.items() if name == "description"}


def _follow_merges(db: Session, rows: dict[str, PlaceInsight], keys: set[str], generated_at: datetime) -> set[str]:
    """Move insights from merged-away places to the kept ones; returns the keys whose row changed.

    When both places have an insight and both keys are in the bundle, nothing moves and _update skips the merged one.
    """
    holders, changed = {row.poi_id: row for row in rows.values()}, set()
    for key, row in list(rows.items()):
        kept = merged_into(db, db.get(POI, row.poi_id))
        if kept is None:
            continue
        holder = holders.get(kept.id)
        if holder is None:
            holders[kept.id] = row
            row.poi_id, row.created_poi, row.generated_at = kept.id, False, generated_at  # not the importer's place
        elif key in keys and holder.source_key in keys:
            continue
        else:  # one story per place: the merged-away row goes, and its key moves over if the bundle still has it
            db.delete(row)
            db.flush()  # source_key is unique
            del rows[key]
            if key not in keys:
                continue
            del rows[holder.source_key]
            rows[key] = holder
            holder.source_key, holder.generated_at = key, generated_at
            _keep_identity(holder)
        changed.add(key)
    return changed


def match_place(db: Session, mine: dict, holders: dict[str, PlaceInsight]) -> tuple[POI | None, bool]:
    """The catalog place within 150 m that is the same place as `mine` (name, category, position, address), and whether only a merge leads to it.

    A merged-away place stands for the kept one. Any other archived place counts only while an insight belongs to it:
    the import withdrew it, or an admin hid it.
    """
    db.flush()  # the application's session does not autoflush: see places this run created, moved or reopened
    lat, lng = mine["latitude"], mine["longitude"]
    d_lat = MATCH_RADIUS_M / 111_000
    d_lng = d_lat / math.cos(math.radians(lat))
    nearby = db.scalars(select(POI).where(
        POI.latitude.between(lat - d_lat, lat + d_lat), POI.longitude.between(lng - d_lng, lng + d_lng),
        POI.catalog_status.in_(["published", "archived"]),
    )).all()
    name, number = normalize_vn_name(mine["name"]), _extract_street_number(mine["address"])
    published: dict[str, tuple[POI, bool]] = {}
    archived: dict[str, tuple[POI, bool]] = {}
    for poi in nearby:
        distance = geodesic_distance_meters(lat, lng, poi.latitude, poi.longitude)
        other_number = _extract_street_number(poi.address)
        if distance > MATCH_RADIUS_M or (number and other_number and number != other_number and distance > BRANCH_DISTANCE_M):
            continue
        theirs = {key: getattr(poi, key) for key in ("name", "aliases", "category", "latitude", "longitude", "address")}
        same_name = name and name == normalize_vn_name(poi.name)
        if not same_name and score_poi_pair(mine, theirs)["classification"] != "likely_duplicate":
            continue
        kept = merged_into(db, poi)
        place = kept or poi
        if kept is None and poi.catalog_status == "archived" and poi.id not in holders:
            continue
        group = published if place.catalog_status == "published" else archived
        if kept is None or place.id not in group:  # a direct match wins over one through a merge
            group[place.id] = (place, kept is not None)
    found = list((published or archived).values())
    if len(found) > 1:
        raise Skip("khớp nhiều địa điểm gần nhau")
    return found[0] if found else (None, False)


def _update(db: Session, point: InsightPoint, row: PlaceInsight, generated_at: datetime) -> str:
    poi, values = db.get(POI, row.poi_id), _insight_values(point)
    if merged_into(db, poi):  # _follow_merges left it here
        raise Skip("địa điểm được gộp vào đã có lời kể khác")
    withdrawn_by_import = row.created_poi and not row.active  # see import_bundle: ownership ends if an admin archived it
    if poi.catalog_status == "archived" and not withdrawn_by_import or row.created_poi and poi.verification_status == HIDDEN:
        raise Skip(HIDDEN_BY_ADMIN)
    if row.created_poi and poi.verification_status == COMMUNITY:
        values["poi_values"] = _update_poi(db, poi, row.poi_values, _poi_values(point))
    if poi.catalog_status == "archived":
        poi.catalog_status = "published"  # the row changes too: it was inactive
    if not _assign(row, values):
        return "unchanged"
    row.generated_at = generated_at
    return "updated"


def _add(db: Session, point: InsightPoint, keys: set[str], holders: dict[str, PlaceInsight], generated_at: datetime) -> str:
    poi_id = str(uuid5(NAMESPACE_URL, f"insight:{point.key}"))
    own = db.get(POI, poi_id)
    lost = own is not None and own.id not in holders and merged_into(db, own) is None  # 0035 was rolled back since
    if lost:
        if own.verification_status == HIDDEN:
            raise Skip(HIDDEN_BY_ADMIN)
        own.catalog_status = "published"
    mine = {
        "name": point.name, "category": ROLE_CATEGORY[point.roles[0]], "latitude": point.lat, "longitude": point.lng, "address": point.address,
    }
    poi, through_merge = (own, False) if lost else match_place(db, mine, holders)
    if poi and (holder := holders.get(poi.id)):
        if holder.source_key in keys:
            raise Skip("địa điểm đã có lời kể khác")
        holder.source_key = point.key  # the place got a new key; it stays with it even if an admin has hidden the place
        if through_merge:
            _keep_identity(holder)
        _update(db, point, holder, generated_at)
        return "updated"
    if poi and poi.catalog_status != "published":
        raise Skip(HIDDEN_BY_ADMIN)
    values = _insight_values(point) | {"generated_at": generated_at, "created_poi": poi is None or lost}
    if lost:  # what the import wrote last is gone too: a column that differs from the bundle counts as an admin's edit
        values["poi_values"] = _poi_values(point)
    if poi is None:
        if own:  # made for this key earlier, now under another key or merged
            raise Skip("địa điểm đã có lời kể khác")
        values["poi_values"] = _poi_values(point)
        poi = POI(
            id=poi_id, stable_key=f"insight:{point.key}", verification_status=COMMUNITY, catalog_status="published",
            **values["poi_values"], **spatial_columns(point.lat, point.lng),
        )
        db.add(poi)
        db.flush()  # the insight refers to it
    holders[poi.id] = PlaceInsight(poi_id=poi.id, **values)
    db.add(holders[poi.id])
    return "created"


def import_bundle(db: Session, bundle: InsightBundle, *, allow_shrink: bool = False, allow_older: bool = False) -> ImportReport:
    """Apply the bundle to the session without committing; on any exception the caller must roll back."""
    if db.get_bind().dialect.name == "postgresql":  # one import at a time, until this transaction ends
        db.execute(select(func.pg_advisory_xact_lock(IMPORT_LOCK)))
    # ponytail: a bundle that changed nothing leaves no date behind; keep a table of imports if that gap ever matters
    newest = db.scalar(select(func.max(PlaceInsight.generated_at)))
    if newest and bundle.generated_at < newest and not allow_older:
        made, last = (f"{to_local_datetime(when):%d/%m/%Y %H:%M}" for when in (bundle.generated_at, newest))
        raise ValueError(f"Gói tạo lúc {made}, cũ hơn gói đã nhập (tạo lúc {last}). Thêm --allow-older nếu đúng ý.")
    rows = {row.source_key: row for row in db.scalars(select(PlaceInsight).order_by(PlaceInsight.source_key))}
    keys = {point.key for point in bundle.points}
    followed = _follow_merges(db, rows, keys, bundle.generated_at)
    holders = {row.poi_id: row for row in rows.values()}
    active = [row for row in rows.values() if row.active]

    report = ImportReport()
    for point in bundle.points:
        row = rows.get(point.key)
        try:
            outcome = _update(db, point, row, bundle.generated_at) if row else _add(db, point, keys, holders, bundle.generated_at)
        except Skip as skip:
            report.reasons[point.key] = str(skip)
        else:
            if outcome == "unchanged" and point.key in followed:
                outcome = "updated"
            setattr(report, outcome, getattr(report, outcome) + 1)

    # Only now is it known which rows a new key took over.
    missing = [row for row in active if row.source_key not in keys]
    if len(missing) * 5 > len(active) and not allow_shrink:
        raise ValueError(f"Gói thiếu {len(missing)}/{len(active)} điểm đang có (quá 20%). Thêm --allow-shrink nếu đúng ý.")
    for row in missing:
        row.active, row.generated_at = False, bundle.generated_at
        poi = db.get(POI, row.poi_id)
        if row.created_poi and poi.verification_status == COMMUNITY and poi.catalog_status == "published":
            poi.catalog_status = "archived"
        elif poi.catalog_status == "archived" or poi.verification_status != HIDDEN:
            row.created_poi = False  # the import did not archive it, so a returning point must not reopen it
    report.withdrawn = len(missing)
    db.flush()
    return report


def describe_errors(error: ValidationError, data) -> list[str]:
    """One line per problem: point key, field, reason. Never the rejected value."""
    def safe(part) -> str:
        return str(part) if re.fullmatch(r"[A-Za-z0-9_.:-]{1,112}", str(part)) else "?"

    lines = []
    for item in error.errors(include_input=False, include_context=False, include_url=False):
        loc, where = item["loc"], ""
        if loc[:1] in (("points",), ("places",)) and len(loc) > 1:
            source = data[loc[0]][loc[1]]
            where = f"điểm {safe(source.get('key') if isinstance(source, dict) else None)} (thứ {loc[1] + 1}), "
            loc = loc[2:]
        lines.append(f"{where}{'.'.join(map(safe, loc)) or 'gói'}: {item['msg'].removeprefix('Value error, ')}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help='bundle file, or "-" for stdin')
    parser.add_argument("--dry-run", action="store_true", help="report the counts and write nothing")
    parser.add_argument("--allow-shrink", action="store_true", help="accept a bundle that drops more than 20%% of the active places")
    parser.add_argument("--allow-older", action="store_true", help="accept a bundle made before the last imported one")
    args = parser.parse_args(argv)

    data = None
    try:
        data = json.loads(sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes())
        bundle = InsightBundle.model_validate(data)
    except ValidationError as error:
        print("Gói bị từ chối, chưa ghi gì:", *describe_errors(error, data), sep="\n  ", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"Không đọc được gói: {error}", file=sys.stderr)
        return 1

    with SessionLocal() as db:  # closing without commit rolls back
        try:
            report = import_bundle(db, bundle, allow_shrink=args.allow_shrink, allow_older=args.allow_older)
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
    for key, reason in report.reasons.items():
        print(f"  {key}: {reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
