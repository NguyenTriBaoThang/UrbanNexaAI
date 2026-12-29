"""Import places to stay. Each file is the full list: a stay that is missing is no longer offered, and old trips keep it.

Run: python -m scripts.import_stays <file> [--dry-run]
"""

import argparse
import datetime as dt
import sys
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, ValidationError, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.trip_entities import TripPlace
from app.schemas.place_insights import AREAS, InsightPosition, StrictModel
from app.services.assistant.pool import HCM_SLUG
from app.services.assistant.stays import EXT
from scripts.import_place_photos import Https, Photo

# Set aside for a room whose price nobody lists, per night. An estimate by level, never shown as the hotel's own price.
LEVEL_VND = {"binh_dan": 550_000, "vua": 1_000_000, "thoai_mai": 2_900_000}  # medians of the prices hotels listed on 29/12/2026
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class Stay(StrictModel):
    key: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,100}$")]
    name: Line
    area: Literal[tuple(AREAS)]
    lat: float = Field(ge=10.3, le=11.2)
    lng: float = Field(ge=106.3, le=107.1)
    address: Line | None
    position: InsightPosition
    stars: int | None = Field(ge=1, le=5)
    tier: Literal["binh_dan", "vua", "thoai_mai"] | None
    price_vnd: int | None = Field(ge=50_000, le=100_000_000)  # one standard room, one night
    price_source: Https | None
    price_seen_on: dt.date | None
    website: Https | None
    near: list[Line] = Field(max_length=3)
    photos: list[Photo] = Field(max_length=3)

    @model_validator(mode="after")
    def sourced(self):
        if len({self.price_vnd is None, self.price_source is None, self.price_seen_on is None}) > 1:
            raise ValueError("giá phải đi cùng nguồn và ngày xem")
        return self


class StayBundle(StrictModel):
    format: Literal["saigon-stays-v1"]
    stays: list[Stay] = Field(min_length=1)

    @field_validator("stays")
    @classmethod
    def distinct(cls, value: list[Stay]) -> list[Stay]:
        if len({item.key for item in value}) != len(value):
            raise ValueError("trùng mã chỗ ở")
        return value


def _row(stay: Stay) -> dict:
    price, basis = (stay.price_vnd, "listed") if stay.price_vnd else (LEVEL_VND[stay.tier], "level") if stay.tier else (0, "unknown")
    details = {"area": stay.area, "tier": stay.tier, "stars": stay.stars, "website": stay.website, "price_source": stay.price_source, "near": stay.near,
               "price_seen_on": stay.price_seen_on and stay.price_seen_on.isoformat(), "photos": [photo.model_dump() for photo in stay.photos], "position": stay.position.model_dump()}
    return {"destination": HCM_SLUG, "name": stay.name, "kind": "cho-o", "lat": stay.lat, "lon": stay.lng, "price": price, "price_basis": basis, "open_hours": {}, "hours_known": False,
            "outdoor": False, "tags": [], "raw_tags": ["khách sạn", AREAS[stay.area]], "description": "", "address": stay.address or "", "photo_url": stay.photos[0].url if stay.photos else None,
            "details": {name: value for name, value in details.items() if value}, "source": "stays", "active": True}


def import_stays(db: Session, bundle: StayBundle) -> dict[str, int]:
    """Add, change and withdraw. Lodging from the first import, whose photos and prices nobody checked, is withdrawn too. The caller commits."""
    rows = {row.ext_id: row for row in db.scalars(select(TripPlace).where(TripPlace.destination == HCM_SLUG, TripPlace.kind == "cho-o"))}
    counts = {"added": 0, "changed": 0, "withdrawn": 0}
    wanted = {EXT + stay.key: _row(stay) for stay in bundle.stays}
    for ext_id, values in wanted.items():
        if (row := rows.get(ext_id)) is None:
            db.add(TripPlace(ext_id=ext_id, **values))
            counts["added"] += 1
        elif any(getattr(row, name) != value for name, value in values.items()):
            for name, value in values.items():
                setattr(row, name, value)
            counts["changed"] += 1
    for ext_id, row in rows.items():
        if ext_id not in wanted and row.active:
            row.active = False
            counts["withdrawn"] += 1
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="report the counts and write nothing")
    args = parser.parse_args()
    try:
        bundle = StayBundle.model_validate_json(args.file.read_bytes())
    except (OSError, ValidationError) as error:
        print(f"Không đọc được tệp, chưa ghi gì: {error}", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        counts = import_stays(db, bundle)
        db.rollback() if args.dry_run else db.commit()
    print(f"{'Chạy thử, chưa ghi. ' if args.dry_run else ''}Thêm {counts['added']}, đổi {counts['changed']}, rút {counts['withdrawn']} chỗ ở.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
