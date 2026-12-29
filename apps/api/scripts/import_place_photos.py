"""Import photos of places that have an insight. Each file is the full list: a place that is missing loses its photos.

Run: python -m scripts.import_place_photos <file> [--dry-run]
"""

import argparse
import sys
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.insight_entities import PlaceInsight
from app.schemas.place_insights import StrictModel

Https = Annotated[str, StringConstraints(pattern=r"^https://[^\s/@]+/\S*$", max_length=1000)]
Local = Annotated[str, StringConstraints(pattern=r"^/images/places/[\w/-]+\.(?:jpg|jpeg|png|webp)$", max_length=300)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Photo(StrictModel):
    url: Https | Local
    source_url: Https  # the page the photo is on: every photo links back to it
    credit: Name
    license: Name | None = None
    sample: bool = False  # shows the dish or the kind of place, not this place: the web says so on the photo


class PlacePhotos(StrictModel):
    key: Name
    photos: list[Photo] = Field(min_length=1, max_length=3)


class PhotoBundle(StrictModel):
    format: Literal["saigon-photos-v1"]
    places: list[PlacePhotos]

    @field_validator("places")
    @classmethod
    def distinct(cls, value: list[PlacePhotos]) -> list[PlacePhotos]:
        if len({item.key for item in value}) != len(value):
            raise ValueError("trùng mã điểm")
        return value


def import_photos(db: Session, bundle: PhotoBundle) -> dict[str, int]:
    """Set, change and clear. The caller commits."""
    wanted = {item.key: [photo.model_dump(exclude=None if photo.sample else {"sample"}) for photo in item.photos] for item in bundle.places}
    rows = list(db.scalars(select(PlaceInsight)))
    changed = 0
    for row in rows:
        photos = wanted.get(row.source_key, [])
        if row.photos != photos:
            row.photos, changed = photos, changed + 1
    return {"changed": changed, "with_photos": sum(bool(row.photos) for row in rows), "unknown": len(wanted.keys() - {row.source_key for row in rows})}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="report the counts and write nothing")
    args = parser.parse_args()
    try:
        bundle = PhotoBundle.model_validate_json(args.file.read_bytes())
    except (OSError, ValidationError) as error:
        print(f"Không đọc được tệp, chưa ghi gì: {error}", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        report = import_photos(db, bundle)
        db.rollback() if args.dry_run else db.commit()
    print(f"{'Chạy thử, chưa ghi. ' if args.dry_run else ''}Đổi {report['changed']} điểm. {report['with_photos']} điểm có ảnh, "
          f"{report['unknown']} mã không có trong danh mục.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
