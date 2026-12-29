"""Community POI Contributions & Admin Sheet Verification Export/Import APIs."""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from geoalchemy2.elements import WKTElement
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.api.guards import public, require_user
from app.api.permissions import P
from app.core.client_ip import client_ip
from app.core.config import settings
from app.db.spatial import geodesic_distance_meters
from app.models.entities import (
    AuditLog,
    Evidence,
    POI,
    POIEntrance,
    PlaceImportBatch,
    PlaceImportCandidate,
    User,
)
from app.services.catalog_boundaries import assign_point_to_admin_unit
from app.services.catalog_h3_geometry import lat_lon_to_cell
from app.services.evidence_service import REQUIRED_FIELDS
from app.services.rate_limit import check_rate_limit
from app.services.xlsx import read_xlsx_rows, write_xlsx_bytes

router = APIRouter(prefix="/api", tags=["poi-contributions"])

COMMUNITY_BATCH_SOURCE = "community_poi_contributions"
COMMUNITY_BATCH_SHA = hashlib.sha256(b"urbannexa:community_poi_contributions:v1").hexdigest()
PUBLICATION_VALIDITY = timedelta(days=365)

# Exact column schema matching the user's POI Verification Sheet (blue / yellow / green headers)
SHEET_COLUMNS: list[tuple[str, str, str, float]] = [
    # (json_key, sheet_header, style_tag, width)
    ("file_tier", "File tier", "blue", 10),
    ("table_name", "Bảng", "blue", 10),
    ("area", "area", "blue", 18),
    ("ingest_id", "ingest_id", "blue", 20),
    ("raw_label", "raw_label", "blue", 28),
    ("place_or_address", "place_or_address", "blue", 16),
    ("place_name_vi", "place_name_vi", "yellow", 30),
    ("place_category_l2", "place_category_l2", "yellow", 22),
    ("main_or_alley", "main_or_alley", "yellow", 16),
    ("house_number", "house_number", "yellow", 14),
    ("street_alley_name", "street_alley_name", "yellow", 20),
    ("main_street", "main_street", "yellow", 22),
    ("street_area_vi_post2025", "street_area_vi_post2025", "blue", 26),
    ("address_short_vi", "address_short_vi", "yellow", 26),
    ("latitude", "latitude", "yellow", 14),
    ("longitude", "longitude", "yellow", 14),
    ("street_name_vi", "street_name_vi", "blue", 22),
    ("address_text_vi_post2025", "address_text_vi_post2025", "blue", 34),
    ("place_address_full_vi_post2025", "place_address_full_vi_post2025", "blue", 40),
    ("map_url", "Bản đồ", "blue", 36),
    ("classification_basis", "Căn cứ phân loại", "blue", 28),
    ("verify_status", "verify_status", "green", 16),
    ("review_note", "review_note", "green", 28),
    ("entrance_lat", "entrance_lat", "green", 14),
    ("entrance_lng", "entrance_lng", "green", 14),
    ("opening_hours", "opening_hours", "blue", 20),
    ("description", "description", "blue", 32),
    ("source_url", "source_url", "blue", 30),
]

HEADER_TO_KEY: dict[str, str] = {}
for _k, _h, _, _ in SHEET_COLUMNS:
    HEADER_TO_KEY[_k.lower()] = _k
    HEADER_TO_KEY[_h.lower()] = _k
# Tolerant aliases for manually edited spreadsheets
HEADER_TO_KEY.update({
    "bảng": "table_name",
    "bang": "table_name",
    "bản đồ": "map_url",
    "ban do": "map_url",
    "căn cứ phân loại": "classification_basis",
    "can cu phan loai": "classification_basis",
    "file_tier": "file_tier",
    "file tier": "file_tier",
    "trạng thái duyệt": "verify_status",
    "status": "verify_status",
})

CATEGORY_L2_MAP: dict[str, str] = {
    "nha hang": "food",
    "quan an": "food",
    "am thuc": "food",
    "an uong": "food",
    "food": "food",
    "quan ca phe": "cafe",
    "ca phe": "cafe",
    "tra sua": "cafe",
    "cafe": "cafe",
    "coffee": "cafe",
    "di san": "heritage",
    "di san & van hoa": "heritage",
    "bao tang": "culture",
    "van hoa": "culture",
    "tham quan": "culture",
    "culture": "culture",
    "heritage": "heritage",
    "khach san": "accommodation",
    "luu tru": "accommodation",
    "khach san & luu tru": "accommodation",
    "homestay": "accommodation",
    "accommodation": "accommodation",
    "cong vien": "nature",
    "thien nhien": "nature",
    "thien nhien & cong vien": "nature",
    "nature": "nature",
    "giai tri": "relaxation",
    "thu gian": "relaxation",
    "thu gian & giai tri": "relaxation",
    "relaxation": "relaxation",
    "thu cong": "handicraft",
    "lang nghe": "handicraft",
    "lang nghe & thu cong": "handicraft",
    "handicraft": "handicraft",
    "mua sam": "shopping",
    "cho": "shopping",
    "trung tam thuong mai": "shopping",
    "shopping": "shopping",
    "doi song dia phuong": "local_life",
    "local_life": "local_life",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _strip_accents(text: str) -> str:
    norm = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in norm if unicodedata.category(ch) != "Mn").lower().strip()


def _canonical_category(label: str) -> str:
    key = re.sub(r"\s+", " ", _strip_accents(label or ""))
    if key in CATEGORY_L2_MAP:
        return CATEGORY_L2_MAP[key]
    for token, cat in CATEGORY_L2_MAP.items():
        if token in key:
            return cat
    return "local_life"


def _compose_short_address(house_number: str, alley: str, main_street: str) -> str:
    hn = house_number.strip()
    al = alley.strip()
    ms = main_street.strip()
    parts = [p for p in (hn, al, ms) if p]
    return " ".join(parts)


def _normalize_record(raw: dict[str, Any], *, default_status: str = "pending") -> dict[str, Any]:
    name = str(raw.get("place_name_vi") or "").strip()
    cat_l2 = str(raw.get("place_category_l2") or "Địa điểm khác").strip()
    main_or_alley_raw = str(raw.get("main_or_alley") or "mainstreet").strip().lower()
    main_or_alley = "alley" if main_or_alley_raw in {"alley", "hem", "hẻm", "trong hẻm", "trong hem"} else "mainstreet"
    house_number = str(raw.get("house_number") or "").strip()
    alley_name = str(raw.get("street_alley_name") or "").strip()
    main_street = str(raw.get("main_street") or "").strip()
    area = str(raw.get("area") or "").strip()
    street_area = str(raw.get("street_area_vi_post2025") or "").strip()
    address_short = str(raw.get("address_short_vi") or "").strip() or _compose_short_address(house_number, alley_name, main_street)

    lat = float(raw["latitude"])
    lng = float(raw["longitude"])
    ent_lat_raw = raw.get("entrance_lat")
    ent_lng_raw = raw.get("entrance_lng")
    ent_lat = float(ent_lat_raw) if ent_lat_raw not in (None, "") else None
    ent_lng = float(ent_lng_raw) if ent_lng_raw not in (None, "") else None

    ingest_id = str(raw.get("ingest_id") or "").strip()
    if not ingest_id:
        seed = f"{_strip_accents(name)}|{round(lat, 5)}|{round(lng, 5)}"
        ingest_id = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]

    street_name_vi = str(raw.get("street_name_vi") or main_street).strip()
    address_text = str(raw.get("address_text_vi_post2025") or "").strip()
    if not address_text:
        address_text = ", ".join(p for p in (address_short, street_area) if p)
    place_address_full = str(raw.get("place_address_full_vi_post2025") or "").strip()
    if not place_address_full:
        place_address_full = ", ".join(p for p in (name, address_text) if p)

    raw_label = str(raw.get("raw_label") or "").strip() or f"{name} - {address_short}".strip(" -")
    map_url = str(raw.get("map_url") or "").strip() or f"https://www.google.com/maps?q={lat:.6f},{lng:.6f}"
    basis = str(raw.get("classification_basis") or "").strip() or f"Đóng góp cộng đồng ({cat_l2})"
    verify_status = str(raw.get("verify_status") or default_status).strip().lower() or default_status

    return {
        "file_tier": str(raw.get("file_tier") or "C").strip() or "C",
        "table_name": str(raw.get("table_name") or "poi").strip() or "poi",
        "area": area,
        "ingest_id": ingest_id,
        "raw_label": raw_label,
        "place_or_address": str(raw.get("place_or_address") or "place").strip() or "place",
        "place_name_vi": name,
        "place_category_l2": cat_l2,
        "main_or_alley": main_or_alley,
        "house_number": house_number,
        "street_alley_name": alley_name,
        "main_street": main_street,
        "street_area_vi_post2025": street_area,
        "address_short_vi": address_short,
        "latitude": round(lat, 6),
        "longitude": round(lng, 6),
        "street_name_vi": street_name_vi,
        "address_text_vi_post2025": address_text,
        "place_address_full_vi_post2025": place_address_full,
        "map_url": map_url,
        "classification_basis": basis,
        "verify_status": verify_status,
        "review_note": str(raw.get("review_note") or "").strip(),
        "entrance_lat": round(ent_lat, 6) if ent_lat is not None else None,
        "entrance_lng": round(ent_lng, 6) if ent_lng is not None else None,
        "opening_hours": str(raw.get("opening_hours") or "").strip(),
        "description": str(raw.get("description") or "").strip(),
        "source_url": str(raw.get("source_url") or "").strip(),
        "contributor_name": str(raw.get("contributor_name") or "").strip(),
        "contributor_email": str(raw.get("contributor_email") or "").strip(),
    }


def _get_or_create_community_batch(db: Session) -> PlaceImportBatch:
    batch = db.scalar(select(PlaceImportBatch).where(PlaceImportBatch.source_sha256 == COMMUNITY_BATCH_SHA))
    if batch is not None:
        return batch
    batch = PlaceImportBatch(
        id=str(uuid4()),
        source_name=COMMUNITY_BATCH_SOURCE,
        source_sha256=COMMUNITY_BATCH_SHA,
        worksheet_name="POI_Verify",
        record_count=0,
        quality_summary={"source": "community_web_form"},
    )
    db.add(batch)
    db.flush()
    return batch


def _find_possible_duplicate(db: Session, name: str, lat: float, lng: float) -> dict[str, Any] | None:
    target_norm = _strip_accents(name)
    # Fast bounding box pre-filter (~250m)
    candidates = db.scalars(
        select(POI).where(
            POI.latitude.between(lat - 0.0025, lat + 0.0025),
            POI.longitude.between(lng - 0.0025, lng + 0.0025),
        )
    ).all()
    best: dict[str, Any] | None = None
    best_score = 0.0
    for poi in candidates:
        dist_m = geodesic_distance_meters(lat, lng, poi.latitude, poi.longitude)
        sim = SequenceMatcher(None, target_norm, _strip_accents(poi.name)).ratio()
        if (dist_m <= 80 and sim >= 0.72) or (dist_m <= 200 and sim >= 0.88):
            if sim > best_score:
                best_score = sim
                best = {"poi_id": poi.id, "name": poi.name, "distance_m": round(dist_m, 1), "similarity": round(sim, 2)}
    return best


def _serialize_candidate(cand: PlaceImportCandidate) -> dict[str, Any]:
    payload = dict(cand.raw_payload or {})
    payload["verify_status"] = cand.review_status
    return {
        "id": cand.id,
        "ingest_id": cand.external_id,
        "source_row": cand.source_row,
        "review_status": cand.review_status,
        "target_poi_id": cand.target_poi_id,
        "quality_flags": list(cand.quality_flags or []),
        "created_at": cand.created_at.isoformat() if cand.created_at else None,
        "record": payload,
    }


def _promote_candidate_to_poi(db: Session, cand: PlaceImportCandidate, actor: User, review_note: str = "") -> tuple[POI, bool]:
    """Create or update a verified POI (plus optional entrance) from an approved contribution candidate."""
    rec = dict(cand.raw_payload or {})
    lat = float(rec["latitude"])
    lng = float(rec["longitude"])
    name = str(rec.get("place_name_vi") or cand.name).strip()
    cat_l2 = str(rec.get("place_category_l2") or cand.kind).strip()
    category = _canonical_category(cat_l2)
    address = str(rec.get("address_text_vi_post2025") or rec.get("address_short_vi") or "").strip()
    district = str(rec.get("street_area_vi_post2025") or rec.get("area") or "TP. Hồ Chí Minh").strip()
    opening_hours = str(rec.get("opening_hours") or "").strip() or None
    description = str(rec.get("description") or "").strip() or (
        f"{name} ({cat_l2}) tại {address}." if address else f"{name} ({cat_l2})."
    )
    source_url = str(rec.get("source_url") or "").strip() or None
    if source_url and not source_url.startswith(("http://", "https://")):
        source_url = None

    h3_r9 = lat_lon_to_cell(lat, lng, 9)
    h3_r8 = lat_lon_to_cell(lat, lng, 8)
    admin_unit_id = None
    ward_code = None
    boundary_version = None
    try:
        assigned = assign_point_to_admin_unit(db, lat, lng)
        if assigned and assigned.admin_unit_id:
            admin_unit_id = assigned.admin_unit_id
            ward_code = assigned.ward_code
            boundary_version = assigned.boundary_version
    except Exception:
        pass

    poi = db.get(POI, cand.target_poi_id) if cand.target_poi_id else None
    is_new = poi is None
    if poi is None:
        poi = POI(
            id=f"poi-contrib-{cand.external_id[:12]}",
            stable_key=f"contrib-{cand.external_id}",
            name=name,
            description=description,
            district=district,
            latitude=lat,
            longitude=lng,
            geom=WKTElement(f"POINT({lng} {lat})", srid=4326),
            h3_r9=h3_r9,
            h3_r8=h3_r8,
            admin_unit_id=admin_unit_id,
            ward_code=ward_code,
            boundary_version=boundary_version,
            category=category,
            address=address,
            source_attribution="Đóng góp cộng đồng (Admin đã kiểm chứng)",
            source_url=source_url,
            opening_hours=opening_hours,
            verification_status="verified",
            catalog_status="published",
            data_revision=1,
            details={"community_schema": rec},
        )
        db.add(poi)
        db.flush()
    else:
        poi.name = name
        poi.description = description
        poi.district = district
        poi.latitude = lat
        poi.longitude = lng
        poi.geom = WKTElement(f"POINT({lng} {lat})", srid=4326)
        poi.h3_r9 = h3_r9
        poi.h3_r8 = h3_r8
        poi.category = category
        poi.address = address
        poi.opening_hours = opening_hours
        poi.source_url = source_url or poi.source_url
        poi.verification_status = "verified"
        poi.catalog_status = "published"
        poi.data_revision = (poi.data_revision or 1) + 1
        existing_details = dict(poi.details or {})
        existing_details["community_schema"] = rec
        poi.details = existing_details

    # Create or update primary entrance if alley/gate coordinates were provided (for Goong Entrance-First routing!)
    ent_lat = rec.get("entrance_lat")
    ent_lng = rec.get("entrance_lng")
    if ent_lat not in (None, "") and ent_lng not in (None, ""):
        e_lat = float(ent_lat)
        e_lng = float(ent_lng)
        existing_ent = db.scalar(select(POIEntrance).where(POIEntrance.poi_id == poi.id, POIEntrance.is_primary.is_(True)))
        label = (
            f"Đầu hẻm {rec.get('street_alley_name') or ''} · {rec.get('main_street') or ''}".strip(" ·")
            if rec.get("main_or_alley") == "alley"
            else f"Cổng chính · {rec.get('main_street') or name}"
        )[:120]
        if existing_ent is None:
            db.add(
                POIEntrance(
                    id=str(uuid4()),
                    poi_id=poi.id,
                    label=label,
                    access_type="dropoff" if rec.get("main_or_alley") == "alley" else "main",
                    latitude=e_lat,
                    longitude=e_lng,
                    geom=WKTElement(f"POINT({e_lng} {e_lat})", srid=4326),
                    is_primary=True,
                    active=True,
                )
            )
        else:
            existing_ent.label = label
            existing_ent.latitude = e_lat
            existing_ent.longitude = e_lng
            existing_ent.geom = WKTElement(f"POINT({e_lng} {e_lat})", srid=4326)
            existing_ent.active = True

    now = _now()
    evidence_uri = source_url or str(rec.get("map_url") or "").strip() or f"https://www.google.com/maps?q={lat:.6f},{lng:.6f}"
    db.add(
        Evidence(
            id=str(uuid4()),
            source_uri=evidence_uri,
            source_type="field_survey",
            source_label="Kiểm duyệt đóng góp cộng đồng (Sheet QA)",
            notes=review_note or "Admin verified community POI contribution and published to catalog.",
            submitted_by=actor.id,
            target_type="poi",
            target_id=poi.id,
            target_revision=poi.data_revision,
            fields_covered=sorted(REQUIRED_FIELDS["poi"]),
            observed_at=now,
            valid_from=now,
            expires_at=now + PUBLICATION_VALIDITY,
            verification_status="verified",
            verified_by=actor.id,
            verified_at=now,
            reviewed_by=actor.id,
            reviewed_at=now,
        )
    )

    rec["verify_status"] = "approved"
    if review_note:
        rec["review_note"] = review_note
    cand.raw_payload = rec
    cand.review_status = "approved"
    cand.target_poi_id = poi.id
    cand.name = name
    cand.kind = cat_l2

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor.id,
            action="poi_contribution.approved",
            target_type="poi",
            target_id=poi.id,
            details={"candidate_id": cand.id, "ingest_id": cand.external_id, "is_new": is_new, "review_note": review_note},
            created_at=now,
        )
    )
    return poi, is_new


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------


class POIContributionCreate(BaseModel):
    place_name_vi: str = Field(..., min_length=2, max_length=180)
    place_category_l2: str = Field(..., min_length=2, max_length=80)
    main_or_alley: Literal["mainstreet", "alley"] = "mainstreet"
    house_number: str = Field(default="", max_length=40)
    street_alley_name: str = Field(default="", max_length=120)
    main_street: str = Field(..., min_length=1, max_length=160)
    area: str = Field(default="", max_length=120)
    street_area_vi_post2025: str = Field(default="", max_length=180)
    address_short_vi: str = Field(default="", max_length=200)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    entrance_lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    entrance_lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    opening_hours: str = Field(default="", max_length=160)
    description: str = Field(default="", max_length=800)
    source_url: str = Field(default="", max_length=300)
    contributor_name: str = Field(default="", max_length=100)
    contributor_email: str = Field(default="", max_length=160)

    @field_validator("place_name_vi", "place_category_l2", "main_street")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Trường này không được để trống.")
        return s


class POIContributionReviewRequest(BaseModel):
    action: Literal["approve", "reject"]
    review_note: str = Field(default="", max_length=400)


class VerifiedSheetUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    content_base64: str = Field(..., min_length=4)


# ---------------------------------------------------------------------------
# 1. Public Community Contribution Endpoint
# ---------------------------------------------------------------------------


CONTRIBUTIONS_PER_HOUR = 10  # for one address; an hour and not a day, because phones on one network share an address


@router.post("/poi-contributions", status_code=201, dependencies=[Depends(public("community POI contribution"))])
def submit_poi_contribution(payload: POIContributionCreate, request: Request, db: Session = Depends(get_db)):
    """Allow any user to contribute a POI into SQL staging (pending admin verification)."""
    if settings.rate_limit_enabled:
        address = hashlib.sha256(client_ip(request, settings.trusted_proxy_ips).encode()).hexdigest()[:24]
        if not check_rate_limit(f"{settings.rate_limit_prefix}:contributions:{address}", CONTRIBUTIONS_PER_HOUR, 3600)[0]:
            raise HTTPException(
                429,
                detail={"code": "CONTRIBUTION_LIMIT", "message": f"Mỗi giờ gửi được tối đa {CONTRIBUTIONS_PER_HOUR} địa điểm. Bạn quay lại gửi tiếp sau nhé."},
                headers={"Retry-After": "3600"},
            )
    rec = _normalize_record(payload.model_dump(), default_status="pending")
    batch = _get_or_create_community_batch(db)

    # Deduplicate same ingest_id inside community batch
    existing = db.scalar(
        select(PlaceImportCandidate).where(
            PlaceImportCandidate.batch_id == batch.id,
            PlaceImportCandidate.external_id == rec["ingest_id"],
        )
    )
    if existing is not None:
        # Differentiate slightly if a user re-submits updated details for same spot
        rec["ingest_id"] = f"{rec['ingest_id']}-{uuid4().hex[:4]}"

    flags: list[str] = []
    if not rec["street_area_vi_post2025"]:
        flags.append("street_area_post2025_missing")
    if rec["main_or_alley"] == "alley" and (rec["entrance_lat"] is None or rec["entrance_lng"] is None):
        flags.append("alley_entrance_recommended")

    dup = _find_possible_duplicate(db, rec["place_name_vi"], rec["latitude"], rec["longitude"])
    if dup is not None:
        flags.append(f"possible_duplicate:{dup['name']} ({dup['distance_m']}m)")

    next_row = (
        db.scalar(select(func.max(PlaceImportCandidate.source_row)).where(PlaceImportCandidate.batch_id == batch.id)) or 0
    ) + 1
    cand = PlaceImportCandidate(
        id=str(uuid4()),
        batch_id=batch.id,
        external_id=rec["ingest_id"],
        source_row=next_row,
        name=rec["place_name_vi"],
        kind=rec["place_category_l2"],
        raw_payload=rec,
        quality_flags=flags,
        review_status="pending",
    )
    db.add(cand)
    batch.record_count = (batch.record_count or 0) + 1
    db.commit()
    db.refresh(cand)

    return {
        "status": "pending",
        "message": "Đã ghi nhận đóng góp địa điểm! Bản ghi đang chờ Admin kiểm duyệt qua Sheet trước khi lên bản đồ.",
        "contribution": _serialize_candidate(cand),
        "possible_duplicate": dup,
    }


# ---------------------------------------------------------------------------
# 2. Admin List, Export (JSON / XLSX / CSV), Quick Review & Verified Import
# ---------------------------------------------------------------------------


@router.get("/admin/poi-contributions")
def list_poi_contributions(
    status: Literal["all", "pending", "approved", "rejected"] = "all",
    q: str = Query(default="", max_length=120),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    batch = db.scalar(select(PlaceImportBatch).where(PlaceImportBatch.source_sha256 == COMMUNITY_BATCH_SHA))
    if batch is None:
        return {"counts": {"total": 0, "pending": 0, "approved": 0, "rejected": 0}, "items": []}

    all_rows = db.scalars(
        select(PlaceImportCandidate)
        .where(PlaceImportCandidate.batch_id == batch.id)
        .order_by(PlaceImportCandidate.created_at.desc(), PlaceImportCandidate.source_row.desc())
    ).all()

    counts = {"total": len(all_rows), "pending": 0, "approved": 0, "rejected": 0}
    for r in all_rows:
        if r.review_status in counts:
            counts[r.review_status] += 1

    term = _strip_accents(q)
    filtered = []
    for r in all_rows:
        if status != "all" and r.review_status != status:
            continue
        if term:
            rec = r.raw_payload or {}
            hay = _strip_accents(
                f"{r.name} {r.kind} {rec.get('address_text_vi_post2025', '')} {rec.get('main_street', '')} {r.external_id}"
            )
            if term not in hay:
                continue
        filtered.append(_serialize_candidate(r))

    return {"counts": counts, "items": filtered}


@router.get("/admin/poi-contributions/export")
def export_poi_contributions(
    format: Literal["json", "xlsx", "csv"] = "xlsx",
    status: Literal["all", "pending", "approved", "rejected"] = "all",
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    """Export community POI contributions to JSON, styled Excel Sheet (.xlsx), or Google-Sheets CSV."""
    batch = db.scalar(select(PlaceImportBatch).where(PlaceImportBatch.source_sha256 == COMMUNITY_BATCH_SHA))
    rows: list[PlaceImportCandidate] = []
    if batch is not None:
        query = select(PlaceImportCandidate).where(PlaceImportCandidate.batch_id == batch.id)
        if status != "all":
            query = query.where(PlaceImportCandidate.review_status == status)
        rows = list(db.scalars(query.order_by(PlaceImportCandidate.source_row.asc())).all())

    records: list[dict[str, Any]] = []
    for cand in rows:
        rec = dict(cand.raw_payload or {})
        rec["ingest_id"] = cand.external_id
        rec["verify_status"] = cand.review_status
        records.append(rec)

    stamp = _now().strftime("%Y%m%d_%H%M")
    if format == "json":
        payload = {
            "schema_version": "urbannexa-poi-contribution-v1",
            "exported_at_utc": _now().isoformat(),
            "exported_by": actor.email,
            "filter_status": status,
            "total": len(records),
            "columns": [h for _, h, _, _ in SHEET_COLUMNS],
            "records": [
                {header: rec.get(key, "") for key, header, _, _ in SHEET_COLUMNS}
                for rec in records
            ],
        }
        return Response(
            content=json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="poi_contributions_{stamp}.json"'},
        )

    headers = [h for _, h, _, _ in SHEET_COLUMNS]
    matrix = [[rec.get(key, "") if rec.get(key) is not None else "" for key, _, _, _ in SHEET_COLUMNS] for rec in records]

    if format == "csv":
        sio = io.StringIO()
        writer = csv.writer(sio)
        writer.writerow(headers)
        writer.writerows(matrix)
        # UTF-8 BOM so Excel & Google Sheets open Vietnamese accents cleanly
        csv_bytes = ("\ufeff" + sio.getvalue()).encode("utf-8")
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="poi_contributions_verify_{stamp}.csv"'},
        )

    xlsx_bytes = write_xlsx_bytes(
        headers=headers,
        rows=matrix,
        header_styles=[style for _, _, style, _ in SHEET_COLUMNS],
        col_widths=[w for _, _, _, w in SHEET_COLUMNS],
        sheet_name="POI_Verify",
    )
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="poi_contributions_verify_{stamp}.xlsx"'},
    )


def _parse_uploaded_records(filename: str, raw_bytes: bytes) -> list[dict[str, Any]]:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    raw_dicts: list[dict[str, Any]] = []

    if ext == "json":
        try:
            parsed = json.loads(raw_bytes.decode("utf-8-sig"))
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"File JSON không hợp lệ: {exc}") from None
        items = parsed.get("records") if isinstance(parsed, dict) else parsed
        if not isinstance(items, list):
            raise HTTPException(status_code=422, detail="File JSON cần chứa danh sách bản ghi (array hoặc khóa 'records').")
        for obj in items:
            if not isinstance(obj, dict):
                continue
            mapped = {}
            for k, v in obj.items():
                canon = HEADER_TO_KEY.get(str(k).strip().lower())
                if canon:
                    mapped[canon] = v
            raw_dicts.append(mapped)
        return raw_dicts

    if ext == "xlsx":
        try:
            grid = read_xlsx_rows(io.BytesIO(raw_bytes))
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Không đọc được file Excel .xlsx: {exc}") from None
    elif ext == "csv":
        try:
            text = raw_bytes.decode("utf-8-sig")
            grid = list(csv.reader(io.StringIO(text)))
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Không đọc được file CSV: {exc}") from None
    else:
        raise HTTPException(status_code=422, detail="Chỉ hỗ trợ file .xlsx, .csv hoặc .json.")

    if len(grid) < 2:
        return []
    header_keys = [HEADER_TO_KEY.get(str(cell or "").strip().lower()) for cell in grid[0]]
    for row in grid[1:]:
        if not any(cell not in (None, "") for cell in row):
            continue
        mapped = {}
        for idx, canon in enumerate(header_keys):
            if canon and idx < len(row):
                mapped[canon] = row[idx]
        raw_dicts.append(mapped)
    return raw_dicts


def _parse_verify_decision(raw_status: Any) -> Literal["approved", "rejected", "pending"]:
    token = _strip_accents(str(raw_status or ""))
    if token in {"approved", "approve", "verified", "verify", "duyet", "da duyet", "ok", "yes", "true", "1"}:
        return "approved"
    if token in {"rejected", "reject", "tu choi", "khong duyet", "no", "false", "0"}:
        return "rejected"
    return "pending"


@router.post("/admin/poi-contributions/import-verified")
def import_verified_poi_sheet(
    payload: VerifiedSheetUploadRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    """Import an admin-verified .xlsx / .csv / .json sheet (base64 JSON) and promote approved rows to live SQL POIs."""
    try:
        raw_bytes = base64.b64decode(payload.content_base64, validate=True)
    except Exception:
        raise HTTPException(status_code=422, detail="Nội dung file base64 không hợp lệ.") from None
    if not raw_bytes:
        raise HTTPException(status_code=422, detail="File tải lên rỗng.")
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File vượt quá giới hạn 10 MB.")

    parsed_rows = _parse_uploaded_records(payload.filename or "upload.xlsx", raw_bytes)
    batch = _get_or_create_community_batch(db)
    next_row = (
        db.scalar(select(func.max(PlaceImportCandidate.source_row)).where(PlaceImportCandidate.batch_id == batch.id)) or 0
    )

    approved_new = 0
    approved_updated = 0
    rejected_count = 0
    skipped_pending = 0
    errors: list[str] = []
    promoted_pois: list[dict[str, Any]] = []

    for row_num, raw in enumerate(parsed_rows, start=2):
        try:
            if not str(raw.get("place_name_vi") or "").strip():
                errors.append(f"Dòng {row_num}: Thiếu place_name_vi")
                continue
            if raw.get("latitude") in (None, "") or raw.get("longitude") in (None, ""):
                errors.append(f"Dòng {row_num} ({raw.get('place_name_vi')}): Thiếu latitude/longitude")
                continue

            decision = _parse_verify_decision(raw.get("verify_status"))
            rec = _normalize_record(raw, default_status=decision)

            cand = db.scalar(
                select(PlaceImportCandidate).where(
                    PlaceImportCandidate.batch_id == batch.id,
                    PlaceImportCandidate.external_id == rec["ingest_id"],
                )
            )
            if cand is None:
                next_row += 1
                cand = PlaceImportCandidate(
                    id=str(uuid4()),
                    batch_id=batch.id,
                    external_id=rec["ingest_id"],
                    source_row=next_row,
                    name=rec["place_name_vi"],
                    kind=rec["place_category_l2"],
                    raw_payload=rec,
                    quality_flags=[],
                    review_status="pending",
                )
                db.add(cand)
                db.flush()
                batch.record_count = (batch.record_count or 0) + 1
            else:
                # Merge edited sheet fields back into candidate
                merged = dict(cand.raw_payload or {})
                merged.update(rec)
                cand.raw_payload = merged
                cand.name = rec["place_name_vi"]
                cand.kind = rec["place_category_l2"]

            if decision == "approved":
                poi, is_new = _promote_candidate_to_poi(db, cand, actor, review_note=rec.get("review_note", ""))
                if is_new:
                    approved_new += 1
                else:
                    approved_updated += 1
                promoted_pois.append({"poi_id": poi.id, "name": poi.name, "ingest_id": cand.external_id, "is_new": is_new})
            elif decision == "rejected":
                cand.review_status = "rejected"
                rejected_count += 1
            else:
                skipped_pending += 1
        except Exception as exc:
            errors.append(f"Dòng {row_num}: {exc}")

    db.commit()
    return {
        "status": "ok",
        "filename": payload.filename,
        "total_rows": len(parsed_rows),
        "approved_promoted": approved_new,
        "updated_existing": approved_updated,
        "rejected": rejected_count,
        "skipped_pending": skipped_pending,
        "errors": errors,
        "promoted_pois": promoted_pois,
    }


@router.post("/admin/poi-contributions/{candidate_id}/review")
def review_single_contribution(
    candidate_id: str,
    payload: POIContributionReviewRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    cand = db.get(PlaceImportCandidate, candidate_id)
    if cand is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi đóng góp POI.")

    if payload.action == "approve":
        poi, is_new = _promote_candidate_to_poi(db, cand, actor, review_note=payload.review_note)
        db.commit()
        return {
            "status": "approved",
            "poi_id": poi.id,
            "is_new": is_new,
            "contribution": _serialize_candidate(cand),
        }

    rec = dict(cand.raw_payload or {})
    rec["verify_status"] = "rejected"
    if payload.review_note:
        rec["review_note"] = payload.review_note
    cand.raw_payload = rec
    cand.review_status = "rejected"
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor.id,
            action="poi_contribution.rejected",
            target_type="place_import_candidate",
            target_id=cand.id,
            details={"ingest_id": cand.external_id, "review_note": payload.review_note},
            created_at=_now(),
        )
    )
    db.commit()
    return {"status": "rejected", "contribution": _serialize_candidate(cand)}
