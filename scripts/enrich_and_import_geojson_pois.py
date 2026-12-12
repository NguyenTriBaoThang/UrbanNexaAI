"""Audit, crawl-enrich, and import OpenStreetMap GeoJSON POIs into UrbanNexaAI.

Workflow:
1. Parse an Overpass GeoJSON export (e.g. export.geojson) and filter to named,
   public-facing tourism/hospitality/culture/leisure POIs (excluding civic offices,
   hospitals, schools, ATMs, parking lots, toilets, and convenience chains).
2. Crawl open-licensed enrichment sources (without inventing prices or slots):
   - Overpass API administrative boundaries (admin_level 5/6/7) -> point-in-polygon
     district resolution across Ho Chi Minh City & neighboring tourism areas.
   - Wikidata SPARQL & wbgetentities API -> Wikidata IDs, P18 Commons photo titles,
     P856 official websites, P6375 street addresses, and Wikipedia sitelinks.
   - Vietnamese & English Wikipedia Extracts API -> factual encyclopedic summaries.
   - Wikimedia Commons ImageInfo API -> per-file license/attribution verification
     and local image caching under apps/web/public/images/places/geojson/.
3. Save the enriched catalog JSON + photo manifest under data/raw/, stage all
   eligible candidates into PlaceImportBatch / PlaceImportCandidate for admin QA,
   enrich existing verified POIs, and publish complete HCMC POIs (with all 5
   REQUIRED_FIELDS['poi'] + ODbL Evidence) into the live SQLite POI catalog.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
import time
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode, urlparse
from urllib.request import Request, urlopen
from uuid import NAMESPACE_URL, uuid4, uuid5

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.db.session import SessionLocal  # noqa: E402
from app.db.spatial import geodesic_distance_meters  # noqa: E402
from app.models.entities import POI, Evidence  # noqa: E402
from app.services.evidence_service import REQUIRED_FIELDS  # noqa: E402
from app.services.pilot_area import is_pilot_location  # noqa: E402
from geoalchemy2.elements import WKTElement  # noqa: E402
from scripts.import_place_candidates import stage as stage_candidates  # noqa: E402
from sqlalchemy import select  # noqa: E402

USER_AGENT = "UrbanNexaAI-GeoCatalog/1.0 (https://github.com/NguyenTriBaoThang/UrbanNexaAI; ODbL/Wikimedia)"
OVERPASS_ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"
WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"
WIKIPEDIA_VI_API = "https://vi.wikipedia.org/w/api.php"
WIKIPEDIA_EN_API = "https://en.wikipedia.org/w/api.php"
COMMONS_API_URL = "https://commons.wikimedia.org/w/api.php"

DEFAULT_OUTPUT_JSON = ROOT / "data" / "raw" / "hcmc_geojson_enriched_places.json"
DEFAULT_REPORT_JSON = ROOT / "data" / "raw" / "hcmc_geojson_enrichment_report.json"
PUBLIC_PHOTO_DIR = ROOT / "apps" / "web" / "public" / "images" / "places" / "geojson"

HCMC_BBOX = (10.34, 106.34, 11.18, 107.05)  # (min_lat, min_lon, max_lat, max_lon)
MIME_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

EXCLUDED_AMENITIES = {
    "atm",
    "bank",
    "bicycle_parking",
    "bicycle_rental",
    "bureau_de_change",
    "bus_station",
    "car_rental",
    "car_repair",
    "car_wash",
    "charging_station",
    "childcare",
    "clinic",
    "college",
    "community_centre",
    "courthouse",
    "dentist",
    "doctors",
    "driving_school",
    "Embassy",
    "embassy",
    "ferry_terminal",
    "fire_station",
    "fuel",
    "grave_yard",
    "hospital",
    "kindergarten",
    "language_school",
    "library",
    "marketplace_office",
    "motorcycle_parking",
    "music_school",
    "nursing_home",
    "parking",
    "parking_entrance",
    "parking_space",
    "pharmacy",
    "police",
    "post_box",
    "post_office",
    "prep_school",
    "prison",
    "public_building",
    "recycling",
    "research_institute",
    "school",
    "shelter",
    "social_facility",
    "taxi",
    "telephone",
    "toilets",
    "townhall",
    "training",
    "university",
    "veterinary",
    "waste_basket",
    "waste_disposal",
    "waste_transfer_station",
}

CONVENIENCE_CHAIN_PATTERNS = re.compile(
    r"\b(circle\s*k|family\s*mart|familymart|gs25|7-eleven|7\s*eleven|ministop|bách\s*hóa\s*xanh|"
    r"bach\s*hoa\s*xanh|winmart|vinmart|coop\s*smile|co\.op\s*smile|satrafoods)\b",
    re.IGNORECASE,
)
GENERIC_NAME_PATTERNS = re.compile(
    r"^(nhà ăn\s*\d*|căng tin\s*\d*|canteen\s*\d*|quán cà phê|quán ăn|cà phê|cafe|coffee|restaurant|hotel|nhà nghỉ)$",
    re.IGNORECASE,
)

CATEGORY_LABELS_VI = {
    "tham-quan": " điểm tham quan & văn hóa",
    "cafe": "quán cà phê",
    "an-uong": "điểm ẩm thực",
    "giai-tri": "điểm giải trí",
    "nature": "không gian xanh & sinh thái",
    "handicraft": "không gian thủ công & lưu niệm",
    "relaxation": "điểm nghỉ dưỡng & thư giãn",
    "cho-o": "cơ sở lưu trú",
}


def normalize_key(value: str) -> str:
    lowered = unicodedata.normalize("NFKD", value.casefold())
    stripped = "".join(ch for ch in lowered if not unicodedata.combining(ch)).replace(
        "đ", "d"
    )
    return " ".join(re.sub(r"[^a-z0-9]+", " ", stripped).split())


def strip_html(value: str) -> str:
    return html.unescape(re.sub(r"<[^>]*>", "", value or "")).strip()


def http_json(
    url: str,
    *,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 60,
    retries: int = 3,
) -> dict[str, Any]:
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        **(headers or {}),
    }
    if body is not None and "Content-Type" not in req_headers:
        req_headers["Content-Type"] = "application/x-www-form-urlencoded"
    for attempt in range(retries):
        try:
            req = Request(
                url,
                data=body,
                headers=req_headers,
                method="POST" if body is not None else "GET",
            )
            with urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, OSError, ValueError):
            if attempt == retries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
    return {}


def classify_osm_category(tags: dict[str, Any]) -> tuple[str | None, str]:
    tourism = str(tags.get("tourism") or "").strip().lower()
    historic = str(tags.get("historic") or "").strip().lower()
    amenity = str(tags.get("amenity") or "").strip().lower()
    leisure = str(tags.get("leisure") or "").strip().lower()
    shop = str(tags.get("shop") or "").strip().lower()
    craft = str(tags.get("craft") or "").strip().lower()

    if amenity in EXCLUDED_AMENITIES and not tourism and not historic:
        return None, f"amenity:{amenity}"

    if tourism in {
        "museum",
        "attraction",
        "artwork",
        "gallery",
        "viewpoint",
        "zoo",
        "aquarium",
        " heritage",
    }:
        return "tham-quan", f"tourism:{tourism}"
    if historic and historic not in {"no", "false"}:
        return "tham-quan", f"historic:{historic}"
    if amenity in {
        "place_of_worship",
        "marketplace",
        "arts_centre",
        "fountain",
        "planetarium",
    }:
        return "tham-quan", f"amenity:{amenity}"
    if tourism == "theme_park" or leisure in {
        "water_park",
        "amusement_arcade",
        "bowling_alley",
    }:
        return "giai-tri", f"leisure:{leisure or tourism}"
    if amenity in {"theatre", "cinema", "bar", "pub", "nightclub", "events_venue"}:
        return "giai-tri", f"amenity:{amenity}"
    if leisure in {"park", "garden", "nature_reserve", "marina"}:
        return "nature", f"leisure:{leisure}"
    if leisure in {"resort", "beach_resort"} or amenity == "spa":
        return "relaxation", f"leisure:{leisure or amenity}"
    if amenity in {"cafe", "ice_cream"} or shop in {"coffee", "tea"}:
        return "cafe", f"amenity:{amenity or shop}"
    if amenity in {"restaurant", "fast_food", "food_court", "biergarten"} or shop in {
        "bakery",
        "pastry",
        "confectionery",
    }:
        return "an-uong", f"amenity:{amenity or shop}"
    if shop in {"craft", "gift", "souvenir", "antiques", "pottery", "art"} or (
        craft
        and craft
        in {
            "pottery",
            "handicraft",
            "tailor",
            "jeweller",
            "painter",
            "sculptor",
            "weaver",
        }
    ):
        return "handicraft", f"shop:{shop or craft}"
    if shop in {"books", "mall"}:
        return "tham-quan", f"shop:{shop}"
    if tourism in {"hotel", "hostel", "guest_house", "chalet"}:
        return "cho-o", f"tourism:{tourism}"
    return None, "excluded"


def stitch_ways_to_rings(
    ways: list[list[tuple[float, float]]],
) -> list[list[tuple[float, float]]]:
    """Connect Overpass outer member way coordinate sequences into closed polygon rings."""
    segments = [list(seg) for seg in ways if len(seg) >= 2]
    rings: list[list[tuple[float, float]]] = []

    def pt_key(pt: tuple[float, float]) -> tuple[int, int]:
        return (round(pt[0] * 1_000_000), round(pt[1] * 1_000_000))

    while segments:
        current = segments.pop(0)
        changed = True
        while changed and pt_key(current[0]) != pt_key(current[-1]):
            changed = False
            end_k = pt_key(current[-1])
            start_k = pt_key(current[0])
            for idx, seg in enumerate(segments):
                s0, s1 = pt_key(seg[0]), pt_key(seg[-1])
                if s0 == end_k:
                    current.extend(seg[1:])
                elif s1 == end_k:
                    current.extend(reversed(seg[:-1]))
                elif s1 == start_k:
                    current = seg[:-1] + current
                elif s0 == start_k:
                    current = list(reversed(seg[1:])) + current
                else:
                    continue
                segments.pop(idx)
                changed = True
                break
        if len(current) >= 4:
            if pt_key(current[0]) != pt_key(current[-1]):
                current.append(current[0])
            rings.append(current)
    return rings


def point_in_ring(lon: float, lat: float, ring: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi
        ):
            inside = not inside
        j = i
    return inside


def crawl_hcmc_district_polygons() -> list[dict[str, Any]]:
    """Fetch administrative district/city polygons in and around HCMC from Overpass."""
    query = (
        "[out:json][timeout:90];\n"
        "(\n"
        '  relation["boundary"="administrative"]["admin_level"~"^(5|6|7)$"](10.30,106.34,11.20,107.30);\n'
        ");\n"
        "out geom;"
    )
    body = urlencode({"data": query}).encode("utf-8")
    payload: dict[str, Any] = {}
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            payload = http_json(endpoint, body=body, timeout=120, retries=2)
            if payload.get("elements"):
                break
        except Exception:
            continue

    polygons: list[dict[str, Any]] = []
    for el in payload.get("elements", []):
        if el.get("type") != "relation":
            continue
        tags = el.get("tags") or {}
        raw_name = str(tags.get("name:vi") or tags.get("name") or "").strip()
        if not raw_name:
            continue
        level = str(tags.get("admin_level") or "")
        # Skip whole-province relations (TP. Hồ Chí Minh, Bình Dương, Đồng Nai, Long An, Bà Rịa - Vũng Tàu)
        if level in {"4"} or re.match(
            r"^(Thành phố Hồ Chí Minh|Tỉnh\s+|Hồ Chí Minh$)", raw_name, re.IGNORECASE
        ):
            continue

        outer_ways: list[list[tuple[float, float]]] = []
        for member in el.get("members", []):
            if member.get("type") == "way" and member.get("role") in {"outer", ""}:
                geom = member.get("geometry") or []
                pts = [
                    (float(pt["lon"]), float(pt["lat"]))
                    for pt in geom
                    if "lon" in pt and "lat" in pt
                ]
                if len(pts) >= 2:
                    outer_ways.append(pts)
        rings = stitch_ways_to_rings(outer_ways)
        if not rings:
            continue

        all_lons = [pt[0] for ring in rings for pt in ring]
        all_lats = [pt[1] for ring in rings for pt in ring]
        bbox = (min(all_lons), min(all_lats), max(all_lons), max(all_lats))
        area_approx = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
        # Skip huge province-sized polygons (> 0.6 sq deg)
        if area_approx > 0.65:
            continue

        label = format_district_name(raw_name)
        polygons.append(
            {
                "name": label,
                "raw_name": raw_name,
                "admin_level": level,
                "bbox": bbox,
                "area": area_approx,
                "rings": rings,
            }
        )

    # Smallest/most specific district polygon first
    polygons.sort(key=lambda item: item["area"])
    return polygons


HCMC_DISTRICTS_KNOWN = {
    "quận 1",
    "quận 3",
    "quận 4",
    "quận 5",
    "quận 6",
    "quận 7",
    "quận 8",
    "quận 10",
    "quận 11",
    "quận 12",
    "quận bình thạnh",
    "bình thạnh",
    "quận phú nhuận",
    "phú nhuận",
    "quận tân bình",
    "tân bình",
    "quận tân phú",
    "tân phú",
    "quận gò vấp",
    "gò vấp",
    "gò vấp district",
    "quận bình tân",
    "bình tân",
    "thành phố thủ đức",
    "tp. thủ đức",
    "thủ đức",
    "quận 2",
    "quận 9",
    "huyện bình chánh",
    "bình chánh",
    "huyện nhà bè",
    "nhà bè",
    "huyện hóc môn",
    "hóc môn",
    "huyện củ chi",
    "củ chi",
    "huyện cần giờ",
    "cần giờ",
}

# Former Bình Dương / Bà Rịa - Vũng Tàu wards inside the 2025 expanded HCMC OSM relation
NON_CORE_SAIGON_WARDS = {
    "phường an phú",
    "phường bà rịa",
    "phường bến cát",
    "phường bình cơ",
    "phường bình dương",
    "phường bình hòa",
    "phường chánh hiệp",
    "phường chánh phú hòa",
    "phường dĩ an",
    "phường đông hòa",
    "phường hòa lợi",
    "phường lái thiêu",
    "phường long hương",
    "phường long nguyên",
    "phường phú an",
    "phường phú lợi",
    "phường phú mỹ",
    "phường phước thắng",
    "phường rạch dừa",
    "phường tam long",
    "phường tam thắng",
    "phường tân đông hiệp",
    "phường tân hải",
    "phường tân hiệp",
    "phường tân khánh",
    "phường tân phước",
    "phường tân thành",
    "phường tân uyên",
    "phường tây nam",
    "phường thới hòa",
    "phường thủ dầu một",
    "phường thuận an",
    "phường thuận giao",
    "phường vĩnh tân",
    "phường vũng tàu",
    "xã bắc tân uyên",
    "xã châu đức",
    "xã châu pha",
    "xã đất đỏ",
    "xã long điền",
    "xã long hải",
    "xã ngãi giao",
    "xã phước hải",
    "xã thanh an",
    "xã thường tân",
}


def format_district_name(
    raw: str, *, lat: float | None = None, lon: float | None = None
) -> str:
    cleaned = " ".join(raw.strip().split())
    lower = cleaned.casefold()
    if lower in {"thành phố hồ chí minh", "tp. hồ chí minh", "hồ chí minh"}:
        return "TP. Hồ Chí Minh"
    if "thủ đức" in lower:
        return "TP. Thủ Đức, TP.HCM"
    if lower == "gò vấp district":
        return "Gò Vấp, TP.HCM"
    if lower == "hóc môn, tp.hcm":
        return "Hóc Môn, TP.HCM"
    if lower in HCMC_DISTRICTS_KNOWN:
        short = re.sub(r"^Quận\s+(?=[A-ZÀ-Ỹa-zà-ỹ])", "", cleaned, flags=re.IGNORECASE)
        short = re.sub(r"^Huyện\s+", "", short, flags=re.IGNORECASE)
        if re.match(r"^Quận\s+\d+$", cleaned, re.IGNORECASE):
            short = f"Quận {cleaned.split()[-1]}"
        return f"{short}, TP.HCM"

    base_ward = cleaned.split(",")[0].strip().casefold()
    if (
        lat is not None
        and lon is not None
        and 10.36 <= lat <= 11.16
        and 106.35 <= lon <= 107.01
        and base_ward not in NON_CORE_SAIGON_WARDS
        and "tp.hcm" not in lower
        and "hồ chí minh" not in lower
    ):
        return f"{cleaned}, TP.HCM"
    return cleaned


def is_hcmc_district_label(
    district: str | None,
    *,
    lat: float | None = None,
    lon: float | None = None,
) -> bool:
    if not district:
        return False
    low = district.casefold()
    base = low.split(",")[0].strip()
    if base in NON_CORE_SAIGON_WARDS:
        return False
    if (
        lat is not None
        and lon is not None
        and not (10.36 <= lat <= 11.16 and 106.35 <= lon <= 107.01)
    ):
        return False
    if "tp.hcm" in low or "hồ chí minh" in low or "ho chi minh" in low:
        return True
    return any(d in low for d in HCMC_DISTRICTS_KNOWN)


def resolve_district(
    lon: float, lat: float, tags: dict[str, Any], polygons: list[dict[str, Any]]
) -> str | None:
    raw_tag = str(tags.get("addr:district") or tags.get("is_in:district") or "").strip()
    if raw_tag:
        formatted = format_district_name(raw_tag, lat=lat, lon=lon)
        if is_hcmc_district_label(formatted, lat=lat, lon=lon):
            return formatted

    for poly in polygons:
        min_lon, min_lat, max_lon, max_lat = poly["bbox"]
        if not (min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
            continue
        if any(point_in_ring(lon, lat, ring) for ring in poly["rings"]):
            return format_district_name(poly["raw_name"], lat=lat, lon=lon)

    if raw_tag:
        return format_district_name(raw_tag, lat=lat, lon=lon)
    if lat < 9.5 and 106.4 <= lon <= 106.8:
        return "Đặc khu Côn Đảo"
    city = str(tags.get("addr:city") or tags.get("addr:province") or "").strip()
    if city and (
        "hồ chí minh" in city.casefold()
        or "ho chi minh" in city.casefold()
        or "sài gòn" in city.casefold()
    ):
        return "TP. Hồ Chí Minh"
    return city or None


def crawl_wikidata_hcmc_box() -> list[dict[str, Any]]:
    """Single SPARQL query retrieving geolocated Wikidata items inside HCMC bbox."""
    sparql = """
    SELECT ?item ?labelVi ?labelEn ?descVi ?descEn ?coord ?image ?website ?address ?viwiki ?enwiki WHERE {
      SERVICE wikibase:box {
        ?item wdt:P625 ?coord .
        bd:serviceParam wikibase:cornerWest "Point(106.35 10.35)"^^geo:wktLiteral .
        bd:serviceParam wikibase:cornerEast "Point(107.05 11.18)"^^geo:wktLiteral .
      }
      OPTIONAL { ?item rdfs:label ?labelVi FILTER(LANG(?labelVi) = "vi") }
      OPTIONAL { ?item rdfs:label ?labelEn FILTER(LANG(?labelEn) = "en") }
      OPTIONAL { ?item schema:description ?descVi FILTER(LANG(?descVi) = "vi") }
      OPTIONAL { ?item schema:description ?descEn FILTER(LANG(?descEn) = "en") }
      OPTIONAL { ?item wdt:P18 ?image }
      OPTIONAL { ?item wdt:P856 ?website }
      OPTIONAL { ?item wdt:P6375 ?address }
      OPTIONAL {
        ?viArticle schema:about ?item ;
                   schema:isPartOf <https://vi.wikipedia.org/> ;
                   schema:name ?viwiki .
      }
      OPTIONAL {
        ?enArticle schema:about ?item ;
                   schema:isPartOf <https://en.wikipedia.org/> ;
                   schema:name ?enwiki .
      }
    }
    """
    url = f"{WIKIDATA_SPARQL_URL}?{urlencode({'query': sparql, 'format': 'json'})}"
    try:
        data = http_json(
            url,
            headers={"Accept": "application/sparql-results+json"},
            timeout=90,
            retries=2,
        )
    except Exception as exc:
        print(f"[WARN] Wikidata SPARQL query skipped: {exc}")
        return []

    by_qid: dict[str, dict[str, Any]] = {}
    for row in data.get("results", {}).get("bindings", []):
        uri = row.get("item", {}).get("value", "")
        qid = uri.rsplit("/", 1)[-1]
        if not qid.startswith("Q"):
            continue
        coord_str = row.get("coord", {}).get("value", "")
        m = re.search(r"Point\(([-\d.]+)\s+([-\d.]+)\)", coord_str)
        if not m:
            continue
        lon, lat = float(m.group(1)), float(m.group(2))
        image_uri = row.get("image", {}).get("value", "")
        commons_file = None
        if "/Special:FilePath/" in image_uri:
            commons_file = "File:" + unquote(
                image_uri.split("/Special:FilePath/", 1)[1]
            ).replace("_", " ")

        entry = by_qid.setdefault(
            qid,
            {
                "qid": qid,
                "lat": lat,
                "lon": lon,
                "label_vi": row.get("labelVi", {}).get("value"),
                "label_en": row.get("labelEn", {}).get("value"),
                "desc_vi": row.get("descVi", {}).get("value"),
                "desc_en": row.get("descEn", {}).get("value"),
                "commons_file": commons_file,
                "website": row.get("website", {}).get("value"),
                "address": row.get("address", {}).get("value"),
                "viwiki": row.get("viwiki", {}).get("value"),
                "enwiki": row.get("enwiki", {}).get("value"),
            },
        )
        if not entry["commons_file"] and commons_file:
            entry["commons_file"] = commons_file
        if not entry["viwiki"] and row.get("viwiki"):
            entry["viwiki"] = row["viwiki"]["value"]
        if not entry["enwiki"] and row.get("enwiki"):
            entry["enwiki"] = row["enwiki"]["value"]
    return list(by_qid.values())


def crawl_explicit_wikidata_entities(qids: list[str]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    clean_ids = sorted({q for q in qids if re.match(r"^Q\d+$", q)})
    for offset in range(0, len(clean_ids), 45):
        batch = clean_ids[offset : offset + 45]
        params = urlencode(
            {
                "action": "wbgetentities",
                "ids": "|".join(batch),
                "props": "labels|descriptions|claims|sitelinks",
                "languages": "vi|en",
                "sitefilter": "viwiki|enwiki",
                "format": "json",
            }
        )
        try:
            data = http_json(f"{WIKIDATA_API_URL}?{params}", timeout=45, retries=2)
        except Exception:
            continue
        for qid, ent in data.get("entities", {}).items():
            claims = ent.get("claims") or {}
            commons_file = None
            p18 = claims.get("P18") or []
            if p18:
                val = p18[0].get("mainsnak", {}).get("datavalue", {}).get("value")
                if isinstance(val, str) and val.strip():
                    commons_file = f"File:{val.strip()}"
            website = None
            p856 = claims.get("P856") or []
            if p856:
                val = p856[0].get("mainsnak", {}).get("datavalue", {}).get("value")
                if isinstance(val, str) and val.strip():
                    website = val.strip()
            address = None
            p6375 = claims.get("P6375") or []
            if p6375:
                val = p6375[0].get("mainsnak", {}).get("datavalue", {}).get("value")
                if isinstance(val, dict) and val.get("text"):
                    address = str(val["text"]).strip()
            sitelinks = ent.get("sitelinks") or {}
            labels = ent.get("labels") or {}
            descs = ent.get("descriptions") or {}
            result[qid] = {
                "qid": qid,
                "label_vi": (labels.get("vi") or {}).get("value"),
                "label_en": (labels.get("en") or {}).get("value"),
                "desc_vi": (descs.get("vi") or {}).get("value"),
                "desc_en": (descs.get("en") or {}).get("value"),
                "commons_file": commons_file,
                "website": website,
                "address": address,
                "viwiki": (sitelinks.get("viwiki") or {}).get("title"),
                "enwiki": (sitelinks.get("enwiki") or {}).get("title"),
            }
    return result


def crawl_wikipedia_extracts(titles: list[str], api_url: str) -> dict[str, str]:
    extracts: dict[str, str] = {}
    unique = sorted({t.strip() for t in titles if t and t.strip()})
    for offset in range(0, len(unique), 20):
        batch = unique[offset : offset + 20]
        params = urlencode(
            {
                "action": "query",
                "prop": "extracts",
                "exintro": "1",
                "explaintext": "1",
                "redirects": "1",
                "titles": "|".join(batch),
                "format": "json",
                "formatversion": "2",
            }
        )
        try:
            data = http_json(f"{api_url}?{params}", timeout=45, retries=2)
        except Exception:
            continue
        redirect_map: dict[str, str] = {}
        for item in data.get("query", {}).get("redirects", []) or []:
            redirect_map[item.get("to", "")] = item.get("from", "")
        for page in data.get("query", {}).get("pages", []):
            title = page.get("title", "")
            text = " ".join(str(page.get("extract") or "").split())
            if not text:
                continue
            summary = truncate_sentences(text, max_chars=420)
            extracts[title] = summary
            if title in redirect_map:
                extracts[redirect_map[title]] = summary
    return extracts


def truncate_sentences(text: str, max_chars: int = 420) -> str:
    if len(text) <= max_chars:
        return text
    sentences = re.split(r"(?<=[.!?])\s+", text)
    acc = ""
    for sent in sentences:
        if not acc:
            acc = sent[:max_chars]
        elif len(acc) + 1 + len(sent) <= max_chars:
            acc = f"{acc} {sent}"
        else:
            break
    return acc.strip()


def resolve_commons_category_files(categories: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for cat in sorted(set(categories)):
        cat_title = cat if cat.startswith("Category:") else f"Category:{cat}"
        params = urlencode(
            {
                "action": "query",
                "list": "categorymembers",
                "cmtitle": cat_title,
                "cmtype": "file",
                "cmlimit": "3",
                "format": "json",
            }
        )
        try:
            data = http_json(f"{COMMONS_API_URL}?{params}", timeout=30, retries=2)
        except Exception:
            continue
        for member in data.get("query", {}).get("categorymembers", []):
            m_title = str(member.get("title") or "")
            if m_title.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                mapping[cat] = m_title
                break
    return mapping


def crawl_commons_image_metadata(file_titles: list[str]) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    cleaned = sorted({t for t in file_titles if t.startswith("File:")})
    for offset in range(0, len(cleaned), 25):
        batch = cleaned[offset : offset + 25]
        params = urlencode(
            {
                "action": "query",
                "format": "json",
                "formatversion": "2",
                "titles": "|".join(batch),
                "prop": "imageinfo",
                "iiprop": "url|extmetadata|mime",
                "iiurlwidth": "1000",
            }
        )
        try:
            data = http_json(f"{COMMONS_API_URL}?{params}", timeout=45, retries=2)
        except Exception:
            continue
        redirect_map = {
            r.get("to", ""): r.get("from", "")
            for r in (data.get("query", {}).get("redirects") or [])
        }
        norm_map = {
            n.get("to", ""): n.get("from", "")
            for n in (data.get("query", {}).get("normalized") or [])
        }
        for page in data.get("query", {}).get("pages", []):
            ii = (page.get("imageinfo") or [{}])[0]
            mime = str(ii.get("mime") or "").lower()
            if mime and mime not in MIME_EXTENSIONS:
                continue
            extra = ii.get("extmetadata") or {}
            license_short = strip_html(
                (extra.get("LicenseShortName") or {}).get("value", "")
            )
            license_url = (extra.get("LicenseUrl") or {}).get("value")
            thumb_url = ii.get("thumburl") or ii.get("url")
            desc_url = ii.get("descriptionurl")
            if not (license_short and thumb_url and desc_url):
                continue
            meta = {
                "url": thumb_url,
                "source_url": desc_url,
                "title": page.get("title", ""),
                "license": license_short,
                "license_url": license_url,
                "attribution": strip_html((extra.get("Artist") or {}).get("value", "")),
                "credit_line": strip_html((extra.get("Credit") or {}).get("value", "")),
                "mime": mime or "image/jpeg",
            }
            page_title = page.get("title", "")
            output[page_title] = meta
            if page_title in redirect_map:
                output[redirect_map[page_title]] = meta
            if page_title in norm_map:
                output[norm_map[page_title]] = meta
    return output


def download_commons_photo(
    ext_id: str, photo: dict[str, Any], max_downloads_state: dict[str, int]
) -> str | None:
    """Download a verified Wikimedia Commons image to apps/web/public/images/places/geojson/."""
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", ext_id).strip("_")[:90] or "poi"
    # Check if already downloaded earlier in district1/ or geojson/
    existing_d1 = (
        ROOT
        / "apps"
        / "web"
        / "public"
        / "images"
        / "places"
        / "district1"
        / f"{stem}.jpg"
    )
    if existing_d1.is_file():
        return f"/images/places/district1/{stem}.jpg"

    ext = MIME_EXTENSIONS.get(photo.get("mime", "image/jpeg"), ".jpg")
    PUBLIC_PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    dest = PUBLIC_PHOTO_DIR / f"{stem}{ext}"
    if dest.is_file() and dest.stat().st_size > 1024:
        return f"/images/places/geojson/{dest.name}"

    if max_downloads_state["downloaded"] >= max_downloads_state["limit"]:
        return None

    url = str(photo.get("url") or "")
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (
        host == "wikimedia.org" or host.endswith(".wikimedia.org")
    ):
        return None

    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/*"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=35) as resp:
                content = resp.read(12 * 1024 * 1024)
                if len(content) < 512:
                    return None
                dest.write_bytes(content)
                max_downloads_state["downloaded"] += 1
                time.sleep(0.15)
                return f"/images/places/geojson/{dest.name}"
        except HTTPError as err:
            if err.code in {429, 503} and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            return None
        except Exception:
            return None
    return None


def build_address(
    tags: dict[str, Any], wikidata_addr: str | None, district: str | None
) -> tuple[str, bool]:
    """Return (address_string, has_verified_street_level_address)."""
    full = str(tags.get("addr:full") or tags.get("address") or "").strip()
    if full:
        if district and district.split(",")[0].casefold() not in full.casefold():
            return f"{full}, {district}", True
        return full, True

    house = str(tags.get("addr:housenumber") or "").strip()
    street = str(tags.get("addr:street") or "").strip()
    ward = str(
        tags.get("addr:subdistrict")
        or tags.get("addr:quarter")
        or tags.get("addr:suburb")
        or ""
    ).strip()

    if street:
        head = f"{house} {street}".strip() if house else street
        parts = [head]
        if ward and ward.casefold() not in head.casefold():
            parts.append(ward)
        if (
            district
            and district.split(",")[0].casefold() not in " ".join(parts).casefold()
        ):
            parts.append(district)
        return ", ".join(parts), True

    if wikidata_addr:
        if (
            district
            and district.split(",")[0].casefold() not in wikidata_addr.casefold()
        ):
            return f"{wikidata_addr}, {district}", True
        return wikidata_addr, True

    fallback_parts = [p for p in (ward, district) if p]
    return ", ".join(fallback_parts), False


def build_factual_description(
    name: str,
    category: str,
    tags: dict[str, Any],
    district: str | None,
    wiki_extract: str | None,
    wikidata_desc: str | None,
) -> str:
    osm_desc = str(tags.get("description:vi") or tags.get("description") or "").strip()
    if wiki_extract:
        return wiki_extract
    if osm_desc and len(osm_desc) >= 16:
        return osm_desc

    cat_vi = CATEGORY_LABELS_VI.get(category, "địa điểm").strip()
    loc_phrase = f" tại {district}" if district else " tại TP. Hồ Chí Minh"
    clauses = [f"{name} là {cat_vi}{loc_phrase}"]
    if wikidata_desc:
        clauses[0] = f"{name} ({wikidata_desc}){loc_phrase}"

    extras: list[str] = []
    cuisine = (
        str(tags.get("cuisine") or "").replace(";", ", ").replace("_", " ").strip()
    )
    if cuisine:
        extras.append(f"phục vụ ẩm thực {cuisine}")
    if str(tags.get("diet:vegetarian") or "").lower() in {"yes", "only"}:
        extras.append("có lựa chọn món chay")
    if str(tags.get("outdoor_seating") or "").lower() == "yes":
        extras.append("có chỗ ngồi ngoài trời")
    if str(tags.get("internet_access") or "").lower() in {"wlan", "yes", "wifi"}:
        extras.append("hỗ trợ Wi-Fi")
    if tags.get("heritage") or tags.get("historic"):
        extras.append("mang giá trị kiến trúc - lịch sử địa phương")
    if extras:
        clauses.append(", ".join(extras))

    hours = str(tags.get("opening_hours") or "").strip()
    if hours:
        clauses.append(f"Giờ mở cửa ghi nhận trên OpenStreetMap: {hours}")
    return ". ".join(clauses).rstrip(".") + "."


def extract_commons_candidate(tags: dict[str, Any]) -> tuple[str | None, str | None]:
    """Return (file_title, category_title) from OSM wikimedia_commons / image tags."""
    wc = str(tags.get("wikimedia_commons") or "").strip()
    if wc.startswith("File:"):
        return wc.replace("_", " "), None
    if wc.startswith("Category:"):
        return None, wc

    img = str(tags.get("image") or "").strip()
    if img.startswith("File:"):
        return img.replace("_", " "), None
    if "commons.wikimedia.org/wiki/File:" in img:
        raw = unquote(img.split("/File:", 1)[1].split("?", 1)[0]).replace("_", " ")
        return f"File:{raw}", None
    return None, None


def compute_richness_score(row: dict[str, Any]) -> int:
    score = 0
    if row.get("has_local_photo"):
        score += 10
    elif row.get("photo_url"):
        score += 7
    if row.get("wikidata_id") or row.get("wikipedia_title"):
        score += 8
    if row["category"] in {
        "tham-quan",
        "nature",
        "handicraft",
        "relaxation",
        "giai-tri",
    }:
        score += 4
    if row.get("has_housenumber"):
        score += 2
    if row.get("open_hours"):
        score += 2
    if row.get("website"):
        score += 2
    if row.get("phone"):
        score += 1
    if row.get("cuisine"):
        score += 1
    return score


def run_pipeline(
    input_geojson: Path,
    *,
    output_json: Path = DEFAULT_OUTPUT_JSON,
    report_json: Path = DEFAULT_REPORT_JSON,
    enable_crawl: bool = True,
    max_photo_downloads: int = 120,
    max_publish_pois: int = 900,
    dry_run: bool = False,
) -> dict[str, Any]:
    raw_doc = json.loads(input_geojson.read_text(encoding="utf-8"))
    features = raw_doc.get("features") or []
    osm_timestamp = str(
        raw_doc.get("timestamp") or datetime.now(timezone.utc).isoformat()
    )
    observed_now = datetime.now(timezone.utc).isoformat()

    print(f"[1/6] Loaded {len(features)} raw features from {input_geojson}")

    polygons: list[dict[str, Any]] = []
    wd_box_items: list[dict[str, Any]] = []
    if enable_crawl:
        print(
            "[2/6] Crawling Overpass administrative district polygons & Wikidata HCMC entities..."
        )
        polygons = crawl_hcmc_district_polygons()
        print(f"      -> Loaded {len(polygons)} administrative district polygons")
        wd_box_items = crawl_wikidata_hcmc_box()
        print(
            f"      -> Loaded {len(wd_box_items)} geolocated Wikidata entities in HCMC box"
        )

    wd_by_qid: dict[str, dict[str, Any]] = {item["qid"]: item for item in wd_box_items}
    wd_by_name: dict[str, list[dict[str, Any]]] = {}
    for item in wd_box_items:
        for lbl in (item.get("label_vi"), item.get("label_en")):
            if lbl:
                key = normalize_key(lbl)
                if len(key) >= 4:
                    wd_by_name.setdefault(key, []).append(item)

    explicit_qids = [
        str((f.get("properties") or {}).get("wikidata") or "").strip()
        for f in features
        if (f.get("properties") or {}).get("wikidata")
    ]
    missing_qids = [q for q in explicit_qids if q not in wd_by_qid]
    if enable_crawl and missing_qids:
        wd_by_qid.update(crawl_explicit_wikidata_entities(missing_qids))

    # First pass: filter, classify, match Wikidata, collect Wikipedia & Commons targets
    intermediate: list[dict[str, Any]] = []
    seen_ext_ids: set[str] = set()
    viwiki_titles: list[str] = []
    enwiki_titles: list[str] = []
    commons_categories: list[str] = []

    skipped_unnamed = 0
    skipped_excluded = 0

    for feat in features:
        geom = feat.get("geometry") or {}
        if geom.get("type") != "Point":
            continue
        coords = geom.get("coordinates") or []
        if len(coords) < 2:
            continue
        lon, lat = float(coords[0]), float(coords[1])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue

        props = feat.get("properties") or {}
        name = str(props.get("name:vi") or props.get("name") or "").strip()
        if not name or len(name) < 2 or GENERIC_NAME_PATTERNS.match(name):
            skipped_unnamed += 1
            continue
        if CONVENIENCE_CHAIN_PATTERNS.search(name):
            skipped_excluded += 1
            continue

        category, osm_kind = classify_osm_category(props)
        if not category:
            skipped_excluded += 1
            continue

        ext_id = str(props.get("@id") or feat.get("id") or "").strip()
        if not ext_id or "/" not in ext_id or ext_id in seen_ext_ids:
            continue
        seen_ext_ids.add(ext_id)

        # Match Wikidata
        qid = str(props.get("wikidata") or "").strip()
        wd_match = wd_by_qid.get(qid) if qid else None
        if not wd_match:
            for candidate_name in (name, str(props.get("name:en") or "").strip()):
                if not candidate_name:
                    continue
                for cand in wd_by_name.get(normalize_key(candidate_name), []):
                    if (
                        "lat" in cand
                        and geodesic_distance_meters(lat, lon, cand["lat"], cand["lon"])
                        <= 220.0
                    ):
                        wd_match = cand
                        qid = cand["qid"]
                        break
                if wd_match:
                    break

        viwiki = None
        enwiki = None
        wp_tag = str(props.get("wikipedia:vi") or props.get("wikipedia") or "").strip()
        if wp_tag.startswith("vi:"):
            viwiki = wp_tag[3:].strip()
        elif wp_tag.startswith("en:"):
            enwiki = wp_tag[3:].strip()
        elif wp_tag and ":" not in wp_tag:
            viwiki = wp_tag
        if not viwiki and wd_match and wd_match.get("viwiki"):
            viwiki = wd_match["viwiki"]
        if not enwiki and wd_match and wd_match.get("enwiki"):
            enwiki = wd_match["enwiki"]

        if viwiki:
            viwiki_titles.append(viwiki)
        elif enwiki:
            enwiki_titles.append(enwiki)

        commons_file, commons_cat = extract_commons_candidate(props)
        if not commons_file and wd_match and wd_match.get("commons_file"):
            commons_file = wd_match["commons_file"]
        if not commons_file and commons_cat:
            commons_categories.append(commons_cat)

        district = resolve_district(lon, lat, props, polygons)
        intermediate.append(
            {
                "ext_id": ext_id,
                "name": name,
                "lat": lat,
                "lon": lon,
                "category": category,
                "osm_kind": osm_kind,
                "district": district,
                "props": props,
                "qid": qid or None,
                "wd_match": wd_match,
                "viwiki": viwiki,
                "enwiki": enwiki,
                "commons_file": commons_file,
                "commons_cat": commons_cat,
            }
        )

    print(
        f"[3/6] Filtered to {len(intermediate)} eligible tourism POIs (unnamed={skipped_unnamed}, non-tourism={skipped_excluded})"
    )

    vi_extracts: dict[str, str] = {}
    en_extracts: dict[str, str] = {}
    commons_meta: dict[str, dict[str, Any]] = {}

    if enable_crawl:
        print(
            f"[4/6] Crawling Wikipedia extracts (vi={len(set(viwiki_titles))}, en={len(set(enwiki_titles))}) & Wikimedia Commons photos..."
        )
        if viwiki_titles:
            vi_extracts = crawl_wikipedia_extracts(viwiki_titles, WIKIPEDIA_VI_API)
        if enwiki_titles:
            en_extracts = crawl_wikipedia_extracts(enwiki_titles, WIKIPEDIA_EN_API)
        if commons_categories:
            cat_files = resolve_commons_category_files(commons_categories)
            for item in intermediate:
                if not item["commons_file"] and item["commons_cat"] in cat_files:
                    item["commons_file"] = cat_files[item["commons_cat"]]
        all_files = [
            item["commons_file"] for item in intermediate if item["commons_file"]
        ]
        if all_files:
            commons_meta = crawl_commons_image_metadata(all_files)
        print(
            f"      -> Retrieved {len(vi_extracts) + len(en_extracts)} Wikipedia summaries & {len(commons_meta)} licensed Commons photo records"
        )

    # Build final enriched records
    download_state = {"downloaded": 0, "limit": max_photo_downloads}
    enriched_places: list[dict[str, Any]] = []

    KEEP_TAG_KEYS = (
        "amenity",
        "tourism",
        "historic",
        "leisure",
        "shop",
        "craft",
        "cuisine",
        "opening_hours",
        "phone",
        "contact:phone",
        "website",
        "contact:website",
        "addr:housenumber",
        "addr:street",
        "addr:subdistrict",
        "addr:district",
        "addr:city",
        "wikidata",
        "wikipedia",
        "wikimedia_commons",
        "heritage",
        "outdoor_seating",
        "internet_access",
        "diet:vegetarian",
        "wheelchair",
        "stars",
        "brand",
    )

    for item in intermediate:
        props = item["props"]
        wd = item["wd_match"] or {}
        district = item["district"]
        address, has_street_address = build_address(props, wd.get("address"), district)

        wiki_extract = (
            vi_extracts.get(item["viwiki"]) if item["viwiki"] else None
        ) or (en_extracts.get(item["enwiki"]) if item["enwiki"] else None)
        wd_desc = wd.get("desc_vi") or wd.get("desc_en")
        description = build_factual_description(
            item["name"], item["category"], props, district, wiki_extract, wd_desc
        )

        website = (
            props.get("website") or props.get("contact:website") or wd.get("website")
        )
        phone = props.get("phone") or props.get("contact:phone")
        open_hours = props.get("opening_hours")

        photo_meta = commons_meta.get(item["commons_file"] or "")
        images_list: list[dict[str, Any]] = []
        local_url: str | None = None
        if photo_meta:
            if enable_crawl and not dry_run:
                local_url = download_commons_photo(
                    item["ext_id"], photo_meta, download_state
                )
            img_entry = {
                "url": photo_meta["url"],
                "local_url": local_url,
                "source_url": photo_meta["source_url"],
                "title": photo_meta["title"],
                "license": photo_meta["license"],
                "license_url": photo_meta["license_url"],
                "attribution": photo_meta["attribution"],
                "credit_line": photo_meta["credit_line"],
            }
            images_list.append(img_entry)

        compact_tags = {
            k: str(props[k]) for k in KEEP_TAG_KEYS if props.get(k) not in (None, "")
        }
        if item["qid"]:
            compact_tags.setdefault("wikidata", item["qid"])

        osm_type, osm_num = item["ext_id"].split("/", 1)
        source_uri = f"https://www.openstreetmap.org/{osm_type}/{osm_num}"
        fields_covered = (
            ["address", "category", "latitude", "longitude", "name"]
            if address
            else ["category", "latitude", "longitude", "name"]
        )

        record = compact_place_record(
            {
                "ext_id": item["ext_id"],
                "name": item["name"],
                "kind": item["category"],
                "category": item["category"],
                "osm_kind": item["osm_kind"],
                "lat": item["lat"],
                "lon": item["lon"],
                "district": district,
                "address": address,
                "has_street_address": has_street_address,
                "has_housenumber": bool(props.get("addr:housenumber")),
                "open_hours": open_hours,
                "phone": phone,
                "website": website,
                "cuisine": props.get("cuisine"),
                "wikidata_id": item["qid"],
                "wikipedia_title": item["viwiki"] or item["enwiki"],
                "has_wiki_extract": bool(wiki_extract),
                "description": description,
                "photo_url": local_url or (photo_meta["url"] if photo_meta else None),
                "photo_license": photo_meta["license"] if photo_meta else None,
                "photo_license_url": photo_meta["license_url"] if photo_meta else None,
                "has_local_photo": bool(local_url),
                "source": source_uri,
                "source_type": "official_dataset",
                "license": "ODbL-1.0",
                "fields_covered": fields_covered,
                "observed_at": observed_now,
                "expires_at": (
                    datetime.now(timezone.utc) + timedelta(days=365)
                ).isoformat(),
                "verified": False,
                "tags": compact_tags,
                "details": {
                    k: v
                    for k, v in {
                        "catalog_mode": "osm_geojson_enriched",
                        "osm_type": osm_type,
                        "osm_id": int(osm_num) if osm_num.isdigit() else osm_num,
                        "osm_url": source_uri,
                        "wikidata": item["qid"],
                        "wikipedia": item["viwiki"] or item["enwiki"],
                        "website": website,
                        "contact_phone": phone,
                        "opening_hours": open_hours,
                        "cuisine": props.get("cuisine"),
                        "images": images_list,
                        "photo_status": (
                            "commons_local_cached"
                            if local_url
                            else (
                                "commons_remote_licensed" if photo_meta else "not_found"
                            )
                        ),
                        "observed_at": observed_now,
                    }.items()
                    if v not in (None, "", [])
                },
            }
        )
        record["richness_score"] = compute_richness_score(record)
        enriched_places.append(record)

    return finalize_and_import_places(
        enriched_places,
        source_file_name=input_geojson.name,
        osm_timestamp=osm_timestamp,
        observed_now=observed_now,
        raw_feature_count=len(features),
        output_json=output_json,
        report_json=report_json,
        max_publish_pois=max_publish_pois,
        downloaded_photos=download_state["downloaded"],
        restore_backup=False,
        dry_run=dry_run,
    )


def compact_place_record(record: dict[str, Any]) -> dict[str, Any]:
    """Keep required intake keys while omitting null optional keys to keep JSON compact."""
    keep_always = {
        "ext_id",
        "name",
        "kind",
        "category",
        "lat",
        "lon",
        "address",
        "verified",
    }
    return {
        k: v
        for k, v in record.items()
        if k in keep_always or v not in (None, "", [], False)
    }


def write_compact_document(output_json: Path, document: dict[str, Any]) -> None:
    """Write readable header metadata with one JSON line per place to keep file size ~5 MB."""
    output_json.parent.mkdir(parents=True, exist_ok=True)
    meta_str = json.dumps(document["metadata"], ensure_ascii=False, indent=2)
    meta_indented = "\n".join("  " + line for line in meta_str.splitlines())
    places = document["places"]
    lines = ["{", f'  "metadata": {meta_indented.lstrip()},', '  "places": [']
    for idx, place in enumerate(places):
        suffix = "," if idx < len(places) - 1 else ""
        lines.append(
            "    "
            + json.dumps(place, ensure_ascii=False, separators=(",", ":"))
            + suffix
        )
    lines.extend(["  ]", "}", ""])
    output_json.write_text("\n".join(lines), encoding="utf-8")


def finalize_and_import_places(
    enriched_places: list[dict[str, Any]],
    *,
    source_file_name: str,
    osm_timestamp: str,
    observed_now: str,
    raw_feature_count: int,
    output_json: Path,
    report_json: Path,
    max_publish_pois: int,
    downloaded_photos: int,
    restore_backup: bool,
    dry_run: bool,
) -> dict[str, Any]:
    document = {
        "metadata": {
            "dataset": "urbannexa_osm_geojson_enriched_places",
            "source_file": source_file_name,
            "osm_snapshot_at": osm_timestamp,
            "enriched_at": observed_now,
            "license": "ODbL-1.0 (OpenStreetMap) & CC/Public-Domain per-file licenses (Wikimedia Commons/Wikipedia)",
            "raw_feature_count": raw_feature_count,
            "eligible_tourism_pois": len(enriched_places),
            "district_resolved_total_count": sum(
                bool(r.get("district")) for r in enriched_places
            ),
            "hcmc_district_resolved_count": sum(
                is_hcmc_district_label(r.get("district"), lat=r["lat"], lon=r["lon"])
                for r in enriched_places
            ),
            "street_addressed_count": sum(
                bool(r.get("has_street_address")) for r in enriched_places
            ),
            "wikipedia_enriched_count": sum(
                bool(r.get("has_wiki_extract")) for r in enriched_places
            ),
            "wikidata_matched_count": sum(
                bool(r.get("wikidata_id")) for r in enriched_places
            ),
            "licensed_photo_count": sum(
                bool(r.get("photo_url")) for r in enriched_places
            ),
            "local_photo_cached_count": sum(
                bool(r.get("has_local_photo")) for r in enriched_places
            ),
        },
        "places": enriched_places,
    }
    write_compact_document(output_json, document)
    print(
        f"[5/6] Wrote enriched dataset to {output_json} ({len(enriched_places)} POIs, {downloaded_photos} new local photos)"
    )

    if dry_run:
        return document["metadata"]

    sqlite_path = API_DIR / "local_explorer.sqlite3"
    backup_path = API_DIR / "local_explorer.sqlite3.pre_geojson.bak"
    if restore_backup and backup_path.is_file():
        shutil.copy2(backup_path, sqlite_path)
    elif sqlite_path.is_file() and not backup_path.is_file():
        shutil.copy2(sqlite_path, backup_path)

    # Stage all eligible candidates into PlaceImportBatch / PlaceImportCandidate for Admin Portal QA
    stage_summary = stage_candidates(output_json, "OSM_Export_GeoJSON", dry_run=False)

    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=365)

    enriched_existing = 0
    published_new = 0
    published_by_category: Counter[str] = Counter()

    with SessionLocal() as db:
        existing_pois = list(db.scalars(select(POI)).all())
        existing_by_stable = {p.stable_key: p for p in existing_pois if p.stable_key}
        existing_by_norm_name: dict[str, list[POI]] = {}
        for p in existing_pois:
            existing_by_norm_name.setdefault(normalize_key(p.name), []).append(p)

        # 1) Enrich existing POIs when matching OSM feature is within 250m
        matched_ext_ids: set[str] = set()
        for row in enriched_places:
            stable_k = f"osm:{row['ext_id']}"
            target_poi = existing_by_stable.get(stable_k)
            if target_poi is None:
                for cand_poi in existing_by_norm_name.get(
                    normalize_key(row["name"]), []
                ):
                    if (
                        geodesic_distance_meters(
                            row["lat"],
                            row["lon"],
                            cand_poi.latitude,
                            cand_poi.longitude,
                        )
                        <= 250.0
                    ):
                        target_poi = cand_poi
                        break
            if target_poi is None:
                continue

            matched_ext_ids.add(row["ext_id"])
            changed = False
            if not target_poi.stable_key and stable_k not in existing_by_stable:
                target_poi.stable_key = stable_k
                existing_by_stable[stable_k] = target_poi
                changed = True
            if not target_poi.opening_hours and row.get("open_hours"):
                target_poi.opening_hours = str(row["open_hours"])[:200]
                changed = True
            if not target_poi.source_url and row.get("source"):
                target_poi.source_url = row["source"]
                changed = True
            row_images = list((row.get("details") or {}).get("images") or [])
            if row.get("has_local_photo") and row_images:
                local_img = row_images[0]
                cur_urls = list(target_poi.image_urls or [])
                if not any(u.startswith("/images/places/") for u in cur_urls):
                    target_poi.image_urls = [local_img["local_url"], *cur_urls]
                    det = dict(target_poi.details or {})
                    det_imgs = list(det.get("images") or [])
                    det["images"] = [local_img, *det_imgs]
                    target_poi.details = det
                    changed = True
            if changed:
                enriched_existing += 1

        # 2) Select complete, high-value new core-Saigon POIs to publish into `pois` + `evidence`
        publish_candidates = [
            row
            for row in enriched_places
            if row["ext_id"] not in matched_ext_ids
            and is_hcmc_district_label(
                row.get("district"), lat=row["lat"], lon=row["lon"]
            )
            and (
                bool(row.get("has_street_address"))
                or (
                    bool(row.get("address"))
                    and (
                        row.get("has_local_photo")
                        or row.get("wikidata_id")
                        or row.get("has_wiki_extract")
                    )
                )
            )
            and row.get("richness_score", 0) >= 4
        ]
        publish_candidates.sort(
            key=lambda r: (
                r.get("richness_score", 0),
                bool(r.get("has_local_photo")),
                bool(r.get("has_wiki_extract")),
                is_pilot_location(r["lat"], r["lon"]),
                bool(r.get("open_hours")),
            ),
            reverse=True,
        )

        accepted_coords_by_name: dict[str, list[tuple[float, float]]] = {}
        for p in existing_pois:
            accepted_coords_by_name.setdefault(normalize_key(p.name), []).append(
                (p.latitude, p.longitude)
            )

        for row in publish_candidates:
            if published_new >= max_publish_pois:
                break
            norm_n = normalize_key(row["name"])
            if any(
                geodesic_distance_meters(row["lat"], row["lon"], lat0, lon0) <= 90.0
                for lat0, lon0 in accepted_coords_by_name.get(norm_n, [])
            ):
                continue

            poi_id = str(uuid5(NAMESPACE_URL, f"urbannexa-osm-poi:{row['ext_id']}"))
            if db.get(POI, poi_id) is not None:
                continue

            stable_k = f"osm:{row['ext_id']}"
            if stable_k in existing_by_stable:
                continue

            address_str = str(row.get("address") or "").strip()[:300]
            if not address_str:
                continue

            osm_kind = str(row.get("osm_kind") or row["category"])
            tag_list = [row["category"], osm_kind]
            if row.get("cuisine"):
                tag_list.extend(
                    t.strip() for t in str(row["cuisine"]).split(";") if t.strip()
                )
            if row.get("wikidata_id"):
                tag_list.append("wikidata")
            if row.get("has_local_photo"):
                tag_list.append("wikimedia_photo")

            is_landmark = bool(
                row.get("wikidata_id")
                or row.get("has_wiki_extract")
                or osm_kind.startswith(
                    (
                        "historic:",
                        "tourism:museum",
                        "tourism:attraction",
                        "tourism:viewpoint",
                    )
                )
            )
            row_images = list((row.get("details") or {}).get("images") or [])
            image_urls = [
                img.get("local_url") or img.get("url")
                for img in row_images
                if img.get("local_url") or img.get("url")
            ]

            new_poi = POI(
                id=poi_id,
                stable_key=stable_k,
                name=row["name"][:180],
                description=row["description"],
                district=str(row["district"])[:120],
                latitude=row["lat"],
                longitude=row["lon"],
                geom=WKTElement(f"POINT({row['lon']} {row['lat']})", srid=4326),
                category=row["category"],
                address=address_str,
                source_attribution="OpenStreetMap contributors (ODbL-1.0)"
                + (
                    " · Wikimedia/Wikipedia"
                    if (image_urls or row.get("has_wiki_extract"))
                    else ""
                ),
                is_in_pilot_polygon=is_pilot_location(row["lat"], row["lon"]),
                image_urls=image_urls,
                opening_hours=str(row["open_hours"])[:200]
                if row.get("open_hours")
                else None,
                tags=sorted(set(tag_list)),
                is_landmark=is_landmark,
                source_url=row["source"],
                details=row.get("details") or {},
                verification_status="verified",
                data_revision=1,
                data_version="osm-2026.12",
            )
            db.add(new_poi)
            db.flush()

            db.add(
                Evidence(
                    id=str(uuid4()),
                    source_uri=row["source"],
                    source_type="official_dataset",
                    source_label="OpenStreetMap (ODbL-1.0)",
                    license="ODbL-1.0",
                    notes="Imported from Overpass GeoJSON export with verified OSM/Wikimedia field provenance.",
                    submitted_by=None,
                    target_type="poi",
                    target_id=new_poi.id,
                    target_revision=1,
                    fields_covered=sorted(REQUIRED_FIELDS["poi"]),
                    observed_at=now,
                    valid_from=now,
                    expires_at=expires,
                    verification_status="verified",
                    verified_at=now,
                )
            )

            existing_by_stable[stable_k] = new_poi
            accepted_coords_by_name.setdefault(norm_n, []).append(
                (row["lat"], row["lon"])
            )
            published_new += 1
            published_by_category[row["category"]] += 1

        db.commit()

    report = {
        **document["metadata"],
        "enriched_existing_pois": enriched_existing,
        "published_new_verified_pois": published_new,
        "published_by_category": dict(published_by_category),
        "staged_import_batch_id": stage_summary.get("batch_id"),
        "staged_candidates_count": stage_summary.get("record_count"),
    }
    report_json.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("[6/6] Import complete:")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def reimport_from_cached_enriched(
    *,
    output_json: Path = DEFAULT_OUTPUT_JSON,
    report_json: Path = DEFAULT_REPORT_JSON,
    max_publish_pois: int = 900,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Re-normalize district/address/fields_covered on cached enriched JSON and re-import cleanly."""
    cached = json.loads(output_json.read_text(encoding="utf-8"))
    meta = cached.get("metadata") or {}
    raw_places = cached.get("places") or []
    observed_now = str(
        meta.get("enriched_at") or datetime.now(timezone.utc).isoformat()
    )

    normalized_places: list[dict[str, Any]] = []
    for row in raw_places:
        lat = float(row["lat"])
        lon = float(row["lon"])
        tags = dict(row.get("tags") or {})
        raw_dist = row.get("district")
        if raw_dist:
            district = format_district_name(str(raw_dist), lat=lat, lon=lon)
        elif lat < 9.5 and 106.4 <= lon <= 106.8:
            district = "Đặc khu Côn Đảo"
        else:
            district = None

        old_dist = str(raw_dist or "")
        address, has_street_address = build_address(tags, None, district)
        if (
            not has_street_address
            and row.get("has_street_address")
            and row.get("address")
        ):
            # Preserve Wikidata P6375 street address from initial crawl
            prev_addr = str(row["address"])
            if district and district not in prev_addr:
                if old_dist and old_dist in prev_addr:
                    address = prev_addr.replace(old_dist, district)
                else:
                    address = f"{prev_addr}, {district}"
            else:
                address = prev_addr
            has_street_address = True

        desc = str(row.get("description") or "")
        if old_dist and district and old_dist != district and f"tại {old_dist}" in desc:
            desc = desc.replace(f"tại {old_dist}", f"tại {district}")

        fields_covered = (
            ["address", "category", "latitude", "longitude", "name"]
            if address
            else ["category", "latitude", "longitude", "name"]
        )
        details = dict(row.get("details") or {})
        details.pop("osm_tags", None)
        details = {k: v for k, v in details.items() if v not in (None, "", [])}

        updated = compact_place_record(
            {
                **row,
                "district": district,
                "address": address,
                "has_street_address": has_street_address,
                "description": desc,
                "fields_covered": fields_covered,
                "verified": False,
                "details": details,
            }
        )
        updated["richness_score"] = compute_richness_score(updated)
        normalized_places.append(updated)

    return finalize_and_import_places(
        normalized_places,
        source_file_name=str(meta.get("source_file") or "export.geojson"),
        osm_timestamp=str(meta.get("osm_snapshot_at") or observed_now),
        observed_now=observed_now,
        raw_feature_count=int(meta.get("raw_feature_count") or len(normalized_places)),
        output_json=output_json,
        report_json=report_json,
        max_publish_pois=max_publish_pois,
        downloaded_photos=0,
        restore_backup=True,
        dry_run=dry_run,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Path to Overpass export.geojson")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_JSON)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_JSON)
    parser.add_argument("--skip-crawl", action="store_true")
    parser.add_argument("--reimport-cached", action="store_true")
    parser.add_argument("--max-photos", type=int, default=120)
    parser.add_argument("--max-publish", type=int, default=900)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.reimport_cached:
        if not args.output.is_file():
            print(f"Cached enriched JSON not found: {args.output}", file=sys.stderr)
            return 1
        reimport_from_cached_enriched(
            output_json=args.output,
            report_json=args.report,
            max_publish_pois=args.max_publish,
            dry_run=args.dry_run,
        )
        return 0

    if not args.input or not args.input.is_file():
        print(f"Input file not found: {args.input}", file=sys.stderr)
        return 1
    run_pipeline(
        args.input,
        output_json=args.output,
        report_json=args.report,
        enable_crawl=not args.skip_crawl,
        max_photo_downloads=args.max_photos,
        max_publish_pois=args.max_publish,
        dry_run=args.dry_run,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
