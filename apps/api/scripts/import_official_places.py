"""Queue facts read on official pages for review. Nothing changes for travelers until an administrator approves each source.

Run: python -m scripts.import_official_places <file> [--dry-run]

One fact is {"value", "source_url", "viewed_on"}; facts from one page on one day become one source, valid for 90 days.
Leave a fact out (or its value null) when the page does not state it. A ticket that is free only for some visitors is not
stated; 0 means the page says entry is free for everyone. A place without poi_id needs all five required facts.
A place that came with a story may be named by `insight_key` instead of poi_id. A page that is not the place's own is
marked "source_type": "other", and `note` tells the reviewer what the page alone does not.
A later edit of a required fact, by an administrator or by a story import that renames the place, makes its price unknown
until the sources are queued and approved again.
"""

import argparse
import json
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid5

from pydantic import AfterValidator, Field, StringConstraints, ValidationError, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.db.types import APP_TIMEZONE, local_today
from app.models.entities import POI, Evidence
from app.models.insight_entities import PlaceInsight
from app.schemas.place_insights import ROLE_CATEGORY, StrictModel, Text
from app.services.catalog_h3_geometry import spatial_columns
from app.services.evidence_service import REQUIRED_FIELDS
from scripts.import_insights import IMPORT_LOCK, Skip, describe_errors, match_place, merged_into

VALID_FOR = timedelta(days=90)
# The categories an administrator can choose in the portal, and those a story import gives.
CATEGORIES = {
    "landmark", "history", "museum", "market", "religious", "park", "food", "craft", "other", "an-uong", "cafe", "tham-quan",
    "giai-tri", "cho-o", "culture", "handicraft", "nature", "relaxation", *ROLE_CATEGORY.values(),
}


def _https(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or any(c.isspace() or not c.isprintable() for c in url):
        raise ValueError("nguồn phải là link https, không kèm tài khoản hoặc khoảng trắng")
    return url


def _known_category(value: str) -> str:
    if value not in CATEGORIES:
        raise ValueError("danh mục lạ")
    return value


def _recent(day: date) -> date:
    if not local_today() - VALID_FOR < day <= local_today():
        raise ValueError("ngày xem phải trong 90 ngày gần đây và không ở tương lai")
    return day


class Fact[T](StrictModel):
    value: T | None
    source_url: Annotated[Text, Field(max_length=1000), AfterValidator(_https)]
    viewed_on: Annotated[date, AfterValidator(_recent)]
    source_type: Literal["official_website", "other"] = "official_website"

    @property
    def source(self) -> tuple[str, date, str]:
        return self.source_url, self.viewed_on, self.source_type


class Facts(StrictModel):
    # Length limits follow the database columns; coordinates stay within the city.
    name: Fact[Annotated[Text, Field(max_length=180)]] | None = None
    address: Fact[Annotated[Text, Field(max_length=300)]] | None = None
    latitude: Fact[Annotated[float, Field(ge=10.3, le=11.2, strict=True)]] | None = None
    longitude: Fact[Annotated[float, Field(ge=106.3, le=107.1, strict=True)]] | None = None
    category: Fact[Annotated[Text, AfterValidator(_known_category)]] | None = None
    ticket_price_vnd: Fact[Annotated[int, Field(ge=0, le=1_000_000_000, strict=True)]] | None = None
    opening_hours: Fact[Annotated[Text, Field(max_length=200)]] | None = None

    def stated(self) -> dict[str, Fact]:
        return {name: fact for name, fact in self if fact is not None and fact.value is not None}

    @model_validator(mode="after")
    def _usable(self) -> "Facts":
        stated = self.stated()
        if not stated:
            raise ValueError("không có thông tin nào")
        position = [stated[name].source if name in stated else None for name in ("latitude", "longitude")]
        if position[0] != position[1]:  # approved one at a time, they would put the place where it never was
            raise ValueError("vĩ độ và kinh độ phải cùng nguồn và cùng ngày xem")
        return self


class OfficialPlace(StrictModel):
    key: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:-]{1,100}$")]  # POI.stable_key adds "official:"
    poi_id: Annotated[Text, Field(max_length=36)] | None = None
    insight_key: Annotated[Text, Field(max_length=100)] | None = None  # PlaceInsight.source_key
    note: Annotated[Text, Field(max_length=500)] | None = None
    facts: Facts

    @model_validator(mode="after")
    def _known_or_complete(self) -> "OfficialPlace":
        if self.poi_id and self.insight_key:
            raise ValueError("chỉ ghi một trong hai: poi_id hoặc insight_key")
        if self.poi_id is None and self.insight_key is None and (missing := REQUIRED_FIELDS["poi"] - self.facts.stated().keys()):
            raise ValueError(f"không có poi_id nên phải có đủ thông tin, đang thiếu: {', '.join(sorted(missing))}")
        return self

    def sources(self) -> Iterator[tuple[str, date, str, dict]]:
        """Each page read on one day, with the values it states."""
        groups: dict[tuple[str, date, str], dict] = {}
        for name, fact in self.facts.stated().items():
            groups.setdefault(fact.source, {})[name] = fact.value
        return ((*source, values) for source, values in groups.items())


class OfficialFile(StrictModel):
    format: Literal["official-places/1"]
    places: list[OfficialPlace] = Field(min_length=1)

    @field_validator("places")
    @classmethod
    def _distinct(cls, value: list[OfficialPlace]) -> list[OfficialPlace]:
        for name in ("key", "poi_id", "insight_key"):
            ids = [found for place in value if (found := getattr(place, name))]
            if len(set(ids)) < len(ids):
                raise ValueError(f"{name} trùng")
        return value


@dataclass
class QueueReport:
    queued: int = 0  # sources
    unchanged: int = 0
    created: int = 0  # places
    ambiguous: list[str] = field(default_factory=list)
    hidden: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)  # insight_key without a story in the catalog


def _find(db: Session, place: OfficialPlace, holders: dict[str, PlaceInsight], own_id: str) -> POI | None:
    """The place these facts are about; None when the catalog does not have it."""
    if place.poi_id:
        poi = db.get(POI, place.poi_id)
        if poi is None:
            raise ValueError(f"{place.key}: poi_id không có trong danh mục.")
        return merged_into(db, poi) or poi
    if own := db.get(POI, own_id):  # made for this key by an earlier run
        return merged_into(db, own) or own
    return match_place(db, {name: fact.value for name, fact in place.facts.stated().items()}, holders)[0]


def _queue(db: Session, poi: POI, notes: str, url: str, viewed_on: date, source_type: str, values: dict) -> bool:
    """Add one pending source, unless the same one is already there, whatever was decided about it."""
    observed_at = datetime.combine(viewed_on, time.min, APP_TIMEZONE).astimezone(timezone.utc)
    same = select(Evidence.proposed_values).where(
        Evidence.target_type == "poi", Evidence.target_id == poi.id, Evidence.target_revision == poi.data_revision,
        Evidence.source_uri == url, Evidence.observed_at == observed_at,
    )
    if values in db.scalars(same).all():
        return False
    db.add(Evidence(
        source_uri=url, source_type=source_type, source_label=url.split("//", 1)[1][:180],
        notes=notes, target_type="poi", target_id=poi.id, target_revision=poi.data_revision,
        fields_covered=sorted(values), proposed_values=values, observed_at=observed_at, valid_from=observed_at,
        expires_at=observed_at + VALID_FOR, verification_status="pending",
    ))
    return True


def queue_places(db: Session, data: OfficialFile) -> QueueReport:
    """Add the sources to the review queue without committing; on any exception the caller must roll back."""
    if db.get_bind().dialect.name == "postgresql":  # one import at a time, until this transaction ends
        db.execute(select(func.pg_advisory_xact_lock(IMPORT_LOCK)))
    holders = {row.poi_id: row for row in db.scalars(select(PlaceInsight))}
    stories = {row.source_key: poi_id for poi_id, row in holders.items()}
    report = QueueReport()
    for place in data.places:
        if place.insight_key:
            if place.insight_key not in stories:
                report.unknown.append(place.key)
                continue
            place.poi_id = stories[place.insight_key]
        own_id = str(uuid5(NAMESPACE_URL, f"official:{place.key}"))
        try:
            poi = _find(db, place, holders, own_id)
        except Skip:
            report.ambiguous.append(place.key)
            continue
        if poi is None:
            facts = place.facts.stated()
            required = {name: facts[name].value for name in REQUIRED_FIELDS["poi"]}
            poi = POI(
                id=own_id, stable_key=f"official:{place.key}", verification_status="pending", data_revision=1,
                **required, **spatial_columns(required["latitude"], required["longitude"]),
            )
            db.add(poi)
            report.created += 1
        elif poi.catalog_status != "published" or poi.verification_status in ("hidden", "rejected"):
            report.hidden.append(place.key)
            continue
        notes = place.note or f"Nhập từ tệp nguồn, mã {place.key}."
        for source in place.sources():
            if _queue(db, poi, notes, *source):
                report.queued += 1
            else:
                report.unchanged += 1
        db.flush()  # the application's session does not autoflush
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="report the counts and write nothing")
    args = parser.parse_args(argv)

    raw = None
    try:
        raw = json.loads(args.file.read_bytes())
        data = OfficialFile.model_validate(raw)
    except ValidationError as error:
        print("Tệp bị từ chối, chưa ghi gì:", *describe_errors(error, raw), sep="\n  ", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"Không đọc được tệp, chưa ghi gì: {error}", file=sys.stderr)
        return 1

    with SessionLocal() as db:  # closing without commit rolls back
        try:
            report = queue_places(db, data)
            if not args.dry_run:
                db.commit()
        except SQLAlchemyError as error:  # its message carries the row values
            print(f"Lỗi cơ sở dữ liệu, chưa ghi gì: {type(error).__name__}", file=sys.stderr)
            return 1
        except ValueError as error:
            print(f"Chưa ghi gì: {error}", file=sys.stderr)
            return 1
    print(f"{'Chạy thử, chưa ghi. ' if args.dry_run else ''}Đưa {report.queued} nguồn vào hàng chờ duyệt, "
          f"{report.unchanged} nguồn đã có sẵn, thêm {report.created} điểm chờ duyệt")
    for key in report.ambiguous:
        print(f"  {key}: khớp nhiều địa điểm gần nhau, hãy ghi poi_id")
    for key in report.hidden:
        print(f"  {key}: địa điểm đang ẩn, bị từ chối hoặc đã rút khỏi danh mục, hãy mở lại ở trang quản trị rồi chạy lại")
    for key in report.unknown:
        print(f"  {key}: chưa có lời kể nào trong danh mục, hãy nhập gói lời kể trước")
    return 0


if __name__ == "__main__":
    sys.exit(main())
