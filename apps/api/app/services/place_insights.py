"""Visitor-story labels, and which places each part of the product may show."""

import json
from pathlib import Path

from sqlalchemy import ColumnElement, and_

from app.core.config import settings
from app.models.entities import POI

# Same bytes as packages/shared/src/insight-labels.json (the API image does not ship packages/).
_GROUPS = json.loads((Path(__file__).resolve().parents[1] / "core" / "insight_labels.json").read_text(encoding="utf-8"))["groups"]

LABELS: dict[str, dict] = {
    f"{group['id']}:{label['id']}": {**label, "group": group["id"], "filter": group["filter"]}
    for group in _GROUPS
    for label in group["labels"]
}
DIET_LABELS = {"an:chay", "an:khong_bo", "an:di_ung"}
DIET_NOTE = "Hỏi lại quán trước khi gọi món."


def visible_poi_statuses() -> list[str]:
    """POI verification statuses travelers may see. Simulated places only outside real-data mode."""
    return ["verified", "community"] + ([] if settings.real_data_only else ["simulated"])


def schedulable_statuses() -> list[str]:
    """Statuses of places a plan or the chat may offer: every place travelers may see."""
    return visible_poi_statuses()


def bookable_statuses() -> list[str]:
    """Statuses of experiences travelers may book, whatever the status of their place."""
    return ["verified"] + ([] if settings.real_data_only else ["simulated"])


def schedulable() -> ColumnElement[bool]:
    """Condition: a plan or the chat may offer the place."""
    return and_(POI.catalog_status == "published", POI.verification_status.in_(schedulable_statuses()))


def in_public_geo_catalog() -> ColumnElement[bool]:
    """Condition: the public geo catalog may list the place. Places nobody verified stay, with their status as a label."""
    hidden = ["draft", "hidden", "rejected", "pending"] + (["simulated", "mock"] if settings.real_data_only else [])
    return and_(POI.catalog_status == "published", POI.verification_status.not_in(hidden))
