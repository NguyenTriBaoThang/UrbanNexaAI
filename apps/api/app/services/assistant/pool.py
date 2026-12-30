"""The places the assistant may schedule: catalog places with visitor labels, mirrored into `trip_places` for the trip tools."""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import POI, Evidence
from app.models.insight_entities import CuratedItinerary, PlaceInsight
from app.models.trip_entities import TripDestination, TripPlace
from app.services.catalog_hours import DAY_KEYS, parse_opening_hours_text
from app.services.evidence_service import utc_now
from app.services.m5.candidates import LOCAL_TZ, visiting_windows
from app.services.place_facts import PlacePrice, current_sources, hours_expired, place_price, place_trust
from app.services.place_insights import schedulable
from app.services.trip.domain import WEEKDAYS

HCM_SLUG = "tp-hcm"
EXT = "poi:"
_KIND = {
    "ca_phe": "cafe", **dict.fromkeys(["an_sang", "an_trua", "an_toi", "an_vat", "nhau"], "an-uong"),
    **dict.fromkeys(["bao_tang", "trien_lam", "tam_linh", "tham_quan", "cong_vien", "cho"], "tham-quan"), "homestay": "cho-o",
}
_TAGS = {
    "gu:ca_phe": "cafe-chill", "gu:lich_su": "lich-su", "gu:nghe_thuat": "van-hoa", "gu:tam_linh": "van-hoa", "gu:thien_nhien": "thien-nhien",
    "gu:chup_anh": "check-in", "gu:mua_sam": "mua-sam", "gu:vui_choi": "soi-dong", "gu:bar_nhac": "soi-dong", "gu:nhau": "soi-dong",
    "kk:yen_tinh": "yen-tinh", "kk:dong_vui": "soi-dong", "ai:gia_dinh": "gia-dinh", "ai:cap_doi": "lang-man", "tien:binh_dan": "gia-re",
    "tien:thoai_mai": "sang-trong", "an:chay": "an-chay", "tn:ban_dia": "an-dia-phuong",
}
# A dish that would be dull twice in one day.
_DISHES = ("phá lấu", "cơm tấm", "hủ tiếu", "bánh mì", "bánh canh", "dimsum", "phở", "bún", "lẩu", "cháo", "chè", "ốc", "mì")
# Dishes recognised in what the model wrote for a stop, longest first: "bún bò" is not also "bún".
_NAMED = re.compile(rf"(?<!\w)(?:{'|'.join(sorted({*_DISHES, 'bún bò', 'bún chả', 'bún đậu', 'bún mắm', 'bún riêu', 'bún cá', 'bún thịt nướng', 'mì quảng', 'lẩu mắm', 'bò kho', 'bánh xèo', 'bánh khọt', 'bánh cuốn', 'bánh bèo', 'bánh tráng', 'gỏi cuốn', 'nem nướng', 'súp cua', 'xôi', 'kem', 'hoành thánh', 'sủi cảo', 'há cảo', 'vịt quay', 'cơm gà', 'cơm niêu', 'sushi', 'ramen', 'pizza', 'trà sữa', 'cà phê vợt', 'cà phê muối'}, key=len, reverse=True))})(?!\w)")
OUTDOOR_ROLES = {"cong_vien", "the_thao"}


def norm(text: str | None) -> str:
    return unicodedata.normalize("NFC", text or "").lower().replace("dim sum", "dimsum")


def fold(text: str | None) -> str:
    plain = unicodedata.normalize("NFD", (text or "").lower().replace("đ", "d"))
    return " ".join("".join(c for c in plain if not unicodedata.combining(c)).split())


def says(text: str, words: str) -> bool:
    """Whether a whole word or phrase stands in the text. Accents count: "ốc" is not "óc"."""
    words = norm(words).strip()
    return bool(words) and re.search(rf"(?<!\w){re.escape(words)}(?!\w)", text) is not None


def dishes_in(text: str) -> list[str]:
    return list(dict.fromkeys(_NAMED.findall(norm(text))))


@dataclass(eq=False)
class Spot:
    id: int
    poi_id: str
    key: str
    name: str
    lat: float
    lon: float
    area: str
    roles: list[str]
    labels: dict[str, str]
    people: int
    price: PlacePrice
    outdoor: bool
    landmark: bool
    keywords: list[str]
    trust: str
    text: str = ""
    dish: str = ""
    # Per date: visiting hours in minutes from midnight (past 1440 after midnight), and whether they are opening hours.
    hours: dict[dt.date, tuple[list[tuple[int, int]], bool]] = field(default_factory=dict)

    @property
    def main(self) -> str:
        return self.roles[0]


def _minutes(at: dt.datetime, day: dt.date) -> int:
    local = at.astimezone(LOCAL_TZ)
    return (local.date() - day).days * 1440 + local.hour * 60 + local.minute


def _weekly(poi: POI) -> dict[str, list[str] | None]:
    structured = poi.structured_hours or parse_opening_hours_text(poi.opening_hours)
    days = structured.get("days") or {}
    return {key: [hour for w in days[key] for hour in (w["open"], "23:59" if w["close"] == "24:00" else w["close"])] or None
            for key in DAY_KEYS if key in days}


def _photos(poi: POI, insight: PlaceInsight) -> list[dict]:
    """The photos of the catalog first, with their credit when it is known, then the imported ones."""
    known = {url: image for image in (poi.details or {}).get("images") or [] for url in (image.get("local_url"), image.get("url")) if url}
    own = [{"url": url, "source_url": known.get(url, {}).get("source_url"), "credit": known.get(url, {}).get("attribution"),
            "license": known.get(url, {}).get("license")} for url in poi.image_urls or []]
    return list({photo["url"]: photo for photo in [*own, *(insight.photos or [])]}.values())[:3]


def _told(poi: POI, insight: PlaceInsight, known: bool, sources: list[Evidence]) -> dict:
    """Who vouches for the place: how many visitors, since when, what they say it suits, and the pages its facts can be checked on."""
    reference = insight.reference or {}
    return {
        "about": reference.get("about"), "links": reference.get("links") or [], "people": insight.people_count, "month": insight.latest_month,
        "fits": [label for label, how in (insight.labels or {}).items() if how == "ke" and label.startswith("ai:")],
        "position": insight.position,
        "hours_from": "map" if known and poi.opening_hours and poi.opening_hours == (insight.poi_values or {}).get("opening_hours") else None,
        "sources": [{"url": url, "label": label, "seen_on": seen} for url, (label, seen) in {
            row.source_uri: (row.source_label, row.observed_at and row.observed_at.date().isoformat())
            for row in sources if row.source_uri.startswith("https://")}.items()],
    }


def _mirror(poi: POI, insight: PlaceInsight, price: PlacePrice, known: bool, outdoor: bool, sources: list[Evidence]) -> dict:
    """The place as a `trip_places` row. `price` holds 0 for unknown there; `price_basis` tells the two apart."""
    photos = _photos(poi, insight)
    return {
        "destination": HCM_SLUG, "name": poi.name, "kind": _KIND.get(insight.roles[0], "giai-tri"), "lat": poi.latitude, "lon": poi.longitude,
        "price": price.per_person_vnd or 0, "price_basis": price.basis, "open_hours": _weekly(poi) if known else {}, "hours_known": known,
        "outdoor": outdoor, "tags": sorted({_TAGS[label] for label in insight.labels if label in _TAGS}), "raw_tags": list(insight.keywords or []),
        "description": insight.summary or (insight.reference or {}).get("about") or "", "address": poi.address or "", "photo_url": photos[0]["url"] if photos else None,
        "details": {"photos": photos, "tips": insight.tips or [], "cautions": insight.cautions or [], "dishes": (insight.keywords or [])[:6],
                    **_told(poi, insight, known, sources)},
        "source": "catalog", "active": True,
    }


def _sync(db: Session, wanted: dict[str, dict]) -> dict[str, int]:
    """Bring the mirrored rows up to date and return their ids. Rows of places no longer offered stay for old trips."""
    rows = {row.ext_id: row for row in db.scalars(select(TripPlace).where(TripPlace.ext_id.startswith(EXT)))}
    for ext_id, row in rows.items():
        if ext_id not in wanted and row.active:
            row.active = False
    for ext_id, values in wanted.items():
        row = rows.get(ext_id)
        if row is None:
            row = rows[ext_id] = TripPlace(ext_id=ext_id)
            db.add(row)
        for name, value in values.items():
            if getattr(row, name) != value:
                setattr(row, name, value)
    db.commit()
    return {ext_id: rows[ext_id].id for ext_id in wanted}


def local_catalog(db: Session, *, lodging: bool = False):
    """Development only, before the first insight import. Never revive a withdrawn set of places."""
    if not settings.assistant_local_catalog or settings.app_env != "development":
        return []
    if db.scalar(select(PlaceInsight.poi_id).limit(1)) is not None:
        return []
    return db.execute(
        select(TripPlace, POI).join(POI, (TripPlace.name == POI.name) & (TripPlace.lat == POI.latitude) & (TripPlace.lon == POI.longitude))
        .where(TripPlace.destination == HCM_SLUG, TripPlace.ext_id.startswith("sai-gon-"), TripPlace.active,
               TripPlace.price > 0, TripPlace.source.startswith("https://"), TripPlace.kind == "cho-o" if lodging else TripPlace.kind != "cho-o",
               schedulable(), POI.verification_status == "verified").order_by(TripPlace.price, TripPlace.id)
    ).all()


def _local_spots(db: Session, dates: list[dt.date]) -> list[Spot]:
    from app.schemas.place_insights import AREAS

    kinds = {"cafe": ["ca_phe"], "an-uong": ["an_trua", "an_toi", "an_sang"], "tham-quan": ["tham_quan"], "giai-tri": ["vui_choi"]}
    spots = []
    for row, poi in local_catalog(db):
        if row.kind not in kinds or not row.open_hours:
            continue
        hours = {}
        for day in dates:
            values = row.open_hours.get(WEEKDAYS[day.weekday()]) or []
            if not all(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d|24:00", value) for value in values):
                continue
            minutes = [int(value[:2]) * 60 + int(value[3:]) for value in values]
            windows = [(a, b if b > a else b + 1440) for a, b in zip(minutes[::2], minutes[1::2]) if a != b]
            hours[day] = (windows, False)
        if len(hours) != len(dates) or not any(intervals for intervals, _ in hours.values()):
            continue
        roles = ["bao_tang", "tham_quan"] if row.kind == "tham-quan" and fold(row.name).startswith("bao tang") else kinds[row.kind]
        area = next((code for code, name in AREAS.items() if (poi.district or "").split(",")[0] == name), "")
        labels = {code: "suy" for code, tag in _TAGS.items() if tag in (row.tags or [])}
        spots.append(Spot(id=row.id, poi_id=poi.id, key=row.ext_id, name=row.name, lat=row.lat, lon=row.lon, area=area, roles=roles,
                          labels=labels, people=0, price=PlacePrice("level", row.price), outdoor=row.outdoor, landmark=poi.is_landmark,
                          keywords=[], trust="recheck", text=norm(row.name), hours=hours))
    return spots


def load(db: Session, dates: list[dt.date]) -> list[Spot]:
    # ponytail: reads the whole pool on every planning (hundreds of places, far quicker than the model); cache it past a few thousand
    if db.get(TripDestination, HCM_SLUG) is None:
        return []
    pairs = db.execute(select(POI, PlaceInsight).join(PlaceInsight, PlaceInsight.poi_id == POI.id)
                       .where(PlaceInsight.active, schedulable()).order_by(POI.id)).all()
    if not pairs and (local := _local_spots(db, dates)):
        return local
    pairs = [(poi, insight) for poi, insight in pairs if insight.roles and insight.roles[0] != "homestay"]
    evidence: dict[str, list[Evidence]] = defaultdict(list)
    for row in db.scalars(select(Evidence).where(Evidence.target_type == "poi", Evidence.target_id.in_([poi.id for poi, _ in pairs]))):
        evidence[row.target_id].append(row)
    now, spots, mirror = utc_now(), [], {}
    for poi, insight in pairs:
        proof = evidence[poi.id]
        expired, price = hours_expired(poi, proof, now), place_price(poi, insight, proof, now)
        outdoor = insight.outdoor if insight.outdoor is not None else insight.roles[0] in OUTDOOR_ROLES
        hours = {}
        for day in dates:
            intervals, known = visiting_windows(poi, insight, expired, dt.datetime.combine(day, dt.time(12), LOCAL_TZ))
            hours[day] = [(_minutes(iv.start_at, day), _minutes(iv.end_at, day)) for iv in intervals], known
        name = norm(poi.name)
        spots.append(Spot(
            id=0, poi_id=poi.id, key=insight.source_key, name=poi.name, lat=poi.latitude, lon=poi.longitude, area=insight.area,
            roles=insight.roles, labels=insight.labels, people=insight.people_count, price=price, outdoor=outdoor, landmark=poi.is_landmark,
            keywords=insight.keywords or [], trust=place_trust(poi, insight, proof, now), hours=hours,
            text=" | ".join([name, *map(norm, poi.aliases or []), *map(norm, insight.keywords or [])]),
            dish=next((dish for text in (name, *map(norm, (insight.keywords or [])[:1])) for dish in _DISHES if says(text, dish)), ""),  # else what visitors mention most
        ))
        known = not expired and bool(_weekly(poi))
        mirror[EXT + poi.id] = _mirror(poi, insight, price, known, outdoor, current_sources(poi, proof, now))
    try:
        ids = _sync(db, mirror)
    except IntegrityError:  # another request mirrored the same new place first
        db.rollback()
        ids = _sync(db, mirror)
    for spot in spots:
        spot.id = ids[EXT + spot.poi_id]
    return spots


def curated(db: Session, spots: list[Spot]) -> list[dict]:
    """Hand-written days whose places can all be scheduled now, each stop with its place under "spot"."""
    by_key = {spot.key: spot for spot in spots}
    days = []
    for row in db.scalars(select(CuratedItinerary).where(CuratedItinerary.active).order_by(CuratedItinerary.key)):
        stops = [{**stop, "spot": by_key.get(stop["place"])} for stop in row.data["stops"]]
        if all(stop["spot"] and stop["role"] in stop["spot"].roles for stop in stops):
            days.append({**row.data, "stops": stops})
    return days
