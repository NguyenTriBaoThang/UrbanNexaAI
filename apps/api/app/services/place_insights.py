"""Visitor-story labels and the visibility of places known only from them."""

import json
from pathlib import Path

from app.core.config import settings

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
