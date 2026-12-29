"""Import what is written about places elsewhere: a short introduction of our own and the pages it rests on.

Each file is the full list: a place that is missing loses its introduction and links. What visitors say stays in the insight.
Run: python -m scripts.import_place_references <file> [--dry-run]
"""

import argparse
import datetime as dt
import sys
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.insight_entities import PlaceInsight
from app.schemas.place_insights import Contactless, StrictModel
from scripts.import_place_photos import Https, Name


class Link(StrictModel):
    url: Https
    label: Name
    seen_on: dt.date | None


class PlaceReference(StrictModel):
    key: Name
    about: Annotated[Contactless, Field(max_length=500)] | None
    links: list[Link] = Field(min_length=1, max_length=4)  # the page an introduction rests on comes first


class ReferenceBundle(StrictModel):
    format: Literal["saigon-references-v1"]
    places: list[PlaceReference]

    @field_validator("places")
    @classmethod
    def distinct(cls, value: list[PlaceReference]) -> list[PlaceReference]:
        if len({item.key for item in value}) != len(value):
            raise ValueError("trùng mã điểm")
        return value


def import_references(db: Session, bundle: ReferenceBundle) -> dict[str, int]:
    """Set, change and clear. The caller commits."""
    wanted = {item.key: item.model_dump(mode="json", exclude={"key"}) for item in bundle.places}
    rows = list(db.scalars(select(PlaceInsight)))
    changed = 0
    for row in rows:
        reference = wanted.get(row.source_key, {})
        if row.reference != reference:
            row.reference, changed = reference, changed + 1
    return {"changed": changed, "with_links": sum(bool(row.reference) for row in rows), "unknown": len(wanted.keys() - {row.source_key for row in rows})}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="report the counts and write nothing")
    args = parser.parse_args()
    try:
        bundle = ReferenceBundle.model_validate_json(args.file.read_bytes())
    except (OSError, ValidationError) as error:
        print(f"Không đọc được tệp, chưa ghi gì: {error}", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        report = import_references(db, bundle)
        db.rollback() if args.dry_run else db.commit()
    print(f"{'Chạy thử, chưa ghi. ' if args.dry_run else ''}Đổi {report['changed']} điểm. {report['with_links']} điểm có nguồn, "
          f"{report['unknown']} mã không có trong danh mục.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
