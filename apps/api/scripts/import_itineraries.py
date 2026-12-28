"""Import the hand-written day itineraries. Each file is the full list: an itinerary missing from it is withdrawn.

From apps/api: python -m scripts.import_itineraries <file> [--dry-run]
"""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.insight_entities import CuratedItinerary, PlaceInsight
from app.services.assistant.brief import ROLES, TRANSPORT, Companions
from app.services.place_insights import LABELS


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CuratedStop(_Strict):
    place: str = Field(min_length=1, max_length=80)  # the source key of a place in the insights package
    role: str
    minutes: int = Field(ge=15, le=300)
    at: int | None = Field(default=None, ge=0, lt=1560)  # minutes from midnight
    note: str = Field(default="", max_length=400)

    @field_validator("role")
    @classmethod
    def known(cls, value: str) -> str:
        if value not in ROLES:
            raise ValueError(f"Unknown role: {value}")
        return value


class CuratedDay(_Strict):
    key: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=120)
    idea: str = Field(default="", max_length=300)
    companions: list[Companions]
    interests: list[str]
    identity: list[Literal["lan_dau", "moi_toi", "o_lau"]]
    transport: str
    price_level: Literal["binh_dan", "vua", "thoai_mai"] | None = None
    start_min: int = Field(ge=0, lt=1440)
    highlight: int | str | None = None
    stops: list[CuratedStop] = Field(min_length=2, max_length=9)

    @field_validator("transport")
    @classmethod
    def known_transport(cls, value: str) -> str:
        if value not in (*TRANSPORT, "metro"):
            raise ValueError(f"Unknown transport: {value}")
        return value

    @field_validator("interests")
    @classmethod
    def known_interests(cls, value: list[str]) -> list[str]:
        if unknown := [code for code in value if f"gu:{code}" not in LABELS and code != "tham_quan"]:
            raise ValueError(f"Unknown interests: {unknown}")
        return value


class CuratedBundle(_Strict):
    format: Literal["saigon-itineraries-v1"]
    generated_at: dt.datetime
    itineraries: list[CuratedDay]

    @field_validator("itineraries")
    @classmethod
    def distinct(cls, value: list[CuratedDay]) -> list[CuratedDay]:
        if len({item.key for item in value}) != len(value):
            raise ValueError("Duplicate itinerary keys")
        return value


def import_itineraries(db: Session, bundle: CuratedBundle) -> dict[str, int]:
    """Add, update and withdraw. The caller commits."""
    rows = {row.key: row for row in db.scalars(select(CuratedItinerary))}
    for item in bundle.itineraries:
        row = rows.get(item.key)
        if row is None:
            db.add(row := CuratedItinerary(key=item.key))
        row.data, row.generated_at, row.active = item.model_dump(mode="json"), bundle.generated_at, True
    kept = {item.key for item in bundle.itineraries}
    withdrawn = [row for key, row in rows.items() if key not in kept and row.active]
    for row in withdrawn:
        row.active = False
    known = set(db.scalars(select(PlaceInsight.source_key).where(PlaceInsight.active)))
    complete = sum(all(stop.place in known for stop in item.stops) for item in bundle.itineraries)
    return {"imported": len(kept), "withdrawn": len(withdrawn), "usable": complete}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    bundle = CuratedBundle.model_validate_json(args.file.read_text(encoding="utf-8"))
    with SessionLocal() as db:
        report = import_itineraries(db, bundle)
        db.rollback() if args.dry_run else db.commit()
    print(f"{'Dry run. ' if args.dry_run else ''}Imported {report['imported']}, withdrawn {report['withdrawn']}. "
          f"{report['usable']} have every place in the catalog and can be offered.")


if __name__ == "__main__":
    main()
