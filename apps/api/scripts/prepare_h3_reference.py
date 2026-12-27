"""Prepare the District 1 comparison layer. No database writes or live imports."""

import argparse
import json
import math
import re
from pathlib import Path


def _features(path: Path, kind: str):
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    if doc["type"] != "FeatureCollection" or "ODbL" not in doc.get("copyright", ""):
        raise ValueError(f"Unexpected source or license in {path.name}")
    seen = set()
    for feature in doc["features"]:
        key = feature["id"]
        if not re.fullmatch(r"(node|way|relation)/[0-9]+", key) or key in seen:
            raise ValueError(f"Invalid or duplicate id: {key}")
        seen.add(key)
        geometry = feature["geometry"]
        if (
            geometry["type"] == "Polygon"
            and feature["properties"].get("highway") == "platform"
            and kind == "LineString"
        ):
            continue  # Platform outlines are not road centerlines.
        if geometry["type"] != kind:
            raise ValueError(f"Unexpected geometry for {key}")
        coords = geometry["coordinates"]
        points = [coords] if kind == "Point" else coords
        if kind == "LineString" and len(points) < 2:
            raise ValueError(f"Invalid road {key}")
        for lon, lat in points:
            if not (math.isfinite(lon) and math.isfinite(lat) and 106.6 < lon < 106.8 and 10.7 < lat < 10.9):
                raise ValueError(f"Outside the District 1 study window: {key}")
        yield key, feature["properties"], coords


def _category(props):
    amenity, tourism = props.get("amenity"), props.get("tourism")
    if amenity == "cafe":
        return "cafe"
    if amenity in {"restaurant", "fast_food", "food_court", "bar", "pub", "ice_cream", "biergarten"}:
        return "food"
    if tourism in {"hotel", "hostel", "guest_house", "motel", "apartment", "resort"}:
        return "cho-o"
    if tourism == "museum":
        return "museum"
    if amenity == "place_of_worship":
        return "religious"
    if props.get("historic"):
        return "history"
    if props.get("leisure") in {"park", "garden"}:
        return "park"
    if amenity == "marketplace":
        return "market"
    if tourism in {"attraction", "artwork", "gallery", "viewpoint"}:
        return "tham-quan"
    if props.get("leisure") or amenity in {"cinema", "theatre", "nightclub"}:
        return "giai-tri"
    return "other"


def prepare(folder: Path) -> dict:
    poi_path = folder / "POIs/POI_Quan1.geojson"
    road_path = folder / "Roads/Roads_Quan1.geojson"
    # Explicit allowlist. Never transfer source contact tags, keys or unrelated files.
    places, roads = [], []
    for key, props, (lon, lat) in _features(poi_path, "Point"):
        address = " ".join(str(props.get(k) or "") for k in ("addr:housenumber", "addr:street")).strip()
        subtype = next(
            (
                props[k]
                for k in ("amenity", "shop", "tourism", "historic", "leisure", "office", "building")
                if props.get(k)
            ),
            "",
        )
        places.append(
            {
                "id": key,
                "name": props.get("name") or props.get("name:vi") or props.get("name:en") or "",
                "lat": lat,
                "lon": lon,
                "category": _category(props),
                "subtype": subtype,
                "address": address,
                "hours": props.get("opening_hours"),
            }
        )
    for key, props, coords in _features(road_path, "LineString"):
        roads.append(
            {
                "id": key,
                "name": props.get("name") or props.get("name:vi") or "",
                "kind": props["highway"],
                "oneway": props.get("oneway"),
                "coordinates": coords,
            }
        )
    return {
        "attribution": "© OpenStreetMap contributors · ODbL 1.0",
        "source": "https://www.openstreetmap.org/copyright",
        "poi_timestamp": json.loads(poi_path.read_bytes())["timestamp"],
        "road_timestamp": json.loads(road_path.read_bytes())["timestamp"],
        "places": places,
        "roads": roads,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Path to DataJson")
    parser.add_argument("--output", type=Path, default=Path("data/h3_q1.json"))
    args = parser.parse_args()
    result = prepare(args.folder)
    args.output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(len(result["places"]), "points,", len(result["roads"]), "road lines")
