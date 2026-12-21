"""Cross-border H3 duplicate candidate detection, multi-signal scoring, review queue, and safe merge (M1-44..46)."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import SequenceMatcher
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.spatial import geodesic_distance_meters
from app.models.admin_geo_entities import POIDuplicateCandidate, POIRedirect
from app.models.entities import (
    AuditLog,
    Booking,
    Evidence,
    Experience,
    ItineraryStop,
    POI,
    POIEntrance,
    POIFootprint,
    PlaceExternalRating,
    PlaceImportCandidate,
    PlaceReview,
)
from app.services.catalog.h3_service import PRIMARY_RES, grid_disk_cells, latlng_to_h3
from app.services.catalog.version_sync_service import notify_catalog_version_change

_GENERIC_PREFIXES = {
    "nha", "hang", "nha hang", "quan", "ca phe", "cafe", "coffee", "tra sua",
    "khach san", "hotel", "bao tang", "museum", "cho", "market", "chua", "den",
    "cua hang", "shop", "store", "tiem", "cong vien", "park", "rooftop", "bar",
}
_BRANCH_RE = re.compile(r"(?:\b(?:chi nhanh|cn|co so|cs|branch|store|so)\s*#?\s*(\d+)\b|#(\d+)\b)")
_FLOOR_RE = re.compile(r"(?:\b(?:tang|lau|floor|fl|level|lvl)\s*([a-z0-9]+)\b|\b(b[1-9]|l[1-9]|g)\b)")
_HOUSENUM_RE = re.compile(r"^\s*(\d+[a-z]?(/\d+[a-z]?)?)\b")
_STREET_STOPWORDS = {"duong", "phuong", "quan", "tp", "ho", "chi", "minh", "hcm", "viet", "nam", "vietnam", "street", "st"}

_COMPATIBLE_CATEGORY_GROUPS = {
    "heritage": "culture_heritage",
    "culture": "culture_heritage",
    "landmark": "culture_heritage",
    "food": "food_drink",
    "coffee": "food_drink",
    "cafe": "food_drink",
    "restaurant": "food_drink",
    "drink": "food_drink",
    "bar": "food_drink",
    "nightlife": "food_drink",
}


@dataclass(frozen=True)
class DedupConfig:
    search_radius_m: float = 250.0
    duplicate_threshold: float = 0.72
    review_threshold: float = 0.50
    threshold_version: str = "dedup-v1"


def _fold_text(value: str | None) -> str:
    if not value:
        return ""
    decomposed = unicodedata.normalize("NFKD", value.strip().casefold().replace("đ", "d"))
    unaccented = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9#]+", " ", unaccented).split())


def _core_name(folded: str) -> str:
    tokens = [tok for tok in folded.split() if tok not in _GENERIC_PREFIXES and not tok.startswith("#")]
    return " ".join(tokens) or folded


def _non_marker_core_tokens(value: str | None) -> set[str]:
    folded = _fold_text(value)
    cleaned = _FLOOR_RE.sub(" ", _BRANCH_RE.sub(" ", folded))
    return {tok for tok in cleaned.split() if tok not in _GENERIC_PREFIXES and not tok.startswith("#")}


def _extract_aliases(poi: POI) -> list[str]:
    names = [poi.name]
    details = poi.details if isinstance(poi.details, dict) else {}
    for key in ("aliases", "alt_names", "alt_name", "name:en", "name_en", "short_name"):
        val = details.get(key)
        if isinstance(val, str) and val.strip():
            names.append(val.strip())
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, str) and item.strip():
                    names.append(item.strip())
    return names


def _extract_source_ids(poi: POI) -> dict[str, str]:
    ids: dict[str, str] = {}
    if poi.google_place_id and poi.google_place_id.strip():
        ids["google_place_id"] = poi.google_place_id.strip()
    details = poi.details if isinstance(poi.details, dict) else {}
    for key in ("osm_id", "external_id", "source_id"):
        val = details.get(key)
        if val is not None and str(val).strip():
            ids[key] = str(val).strip()
    return ids


def _extract_branch_markers(poi: POI) -> set[str]:
    text = f"{_fold_text(poi.name)} {_fold_text(poi.address)}"
    markers = set()
    for m in _BRANCH_RE.finditer(text):
        val = m.group(1) or m.group(2)
        if val:
            markers.add(val)
    return markers


def _extract_floor_markers(poi: POI) -> set[str]:
    text = f"{_fold_text(poi.name)} {_fold_text(poi.address)}"
    markers = set()
    for m in _FLOOR_RE.finditer(text):
        val = m.group(1) or m.group(2)
        if val:
            markers.add(val)
    return markers


def _address_parts(address: str | None) -> tuple[str | None, set[str]]:
    folded = _fold_text(address)
    if not folded:
        return None, set()
    m = _HOUSENUM_RE.match(folded)
    num = m.group(1) if m else None
    rest = folded[m.end() :] if m else folded
    tokens = {t for t in rest.split() if t not in _STREET_STOPWORDS and len(t) >= 2}
    return num, tokens


def _token_jaccard(a: str, b: str) -> float:
    sa, sb = set(a.split()), set(b.split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def score_poi_pair(left: POI, right: POI, config: DedupConfig = DedupConfig()) -> dict[str, object]:
    """Score two POIs across name, aliases, category, address, metric distance, and source IDs (M1-45)."""
    distance_m = round(geodesic_distance_meters(left.latitude, left.longitude, right.latitude, right.longitude), 2)

    # 1. Name & alias similarity (max over raw & core forms)
    names_l = _extract_aliases(left)
    names_r = _extract_aliases(right)
    raw_sims: list[float] = []
    core_sims: list[float] = []
    for nl in names_l:
        fl = _fold_text(nl)
        cl = _core_name(fl)
        for nr in names_r:
            fr = _fold_text(nr)
            cr = _core_name(fr)
            raw_sims.append(max(SequenceMatcher(None, fl, fr).ratio(), _token_jaccard(fl, fr)))
            core_sims.append(max(SequenceMatcher(None, cl, cr).ratio(), _token_jaccard(cl, cr)))
    name_score = round(max(raw_sims or [0.0]), 4)
    core_score = round(max(core_sims or [0.0]), 4)
    alias_matched = name_score > max(
        SequenceMatcher(None, _fold_text(left.name), _fold_text(right.name)).ratio(), 0.0
    ) + 0.05

    # 2. Category match
    cat_l = _fold_text(left.category)
    cat_r = _fold_text(right.category)
    if cat_l and cat_l == cat_r:
        category_score = 1.0
    elif cat_l and cat_r and _COMPATIBLE_CATEGORY_GROUPS.get(cat_l) == _COMPATIBLE_CATEGORY_GROUPS.get(cat_r) and _COMPATIBLE_CATEGORY_GROUPS.get(cat_l) is not None:
        category_score = 0.5
    else:
        category_score = 0.0

    # 3. Address match
    num_l, tok_l = _address_parts(left.address)
    num_r, tok_r = _address_parts(right.address)
    street_jaccard = (len(tok_l & tok_r) / len(tok_l | tok_r)) if (tok_l and tok_r) else 0.0
    if num_l and num_r:
        num_score = 1.0 if num_l == num_r else 0.0
        address_score = round(0.4 * num_score + 0.6 * street_jaccard, 4)
    else:
        address_score = round(street_jaccard, 4)

    # 4. Distance proximity
    distance_score = round(max(0.0, 1.0 - (distance_m / max(1.0, config.search_radius_m))), 4)

    # 5. Source ID check
    src_l = _extract_source_ids(left)
    src_r = _extract_source_ids(right)
    shared_src = any(k in src_r and src_l[k] == src_r[k] for k in src_l)
    distinct_google_id = (
        "google_place_id" in src_l
        and "google_place_id" in src_r
        and src_l["google_place_id"] != src_r["google_place_id"]
    )

    # 6. Branch & Same-Building disambiguation
    br_l = _extract_branch_markers(left)
    br_r = _extract_branch_markers(right)
    explicit_branch_conflict = bool(br_l and br_r and br_l.isdisjoint(br_r))
    # Same brand at >= 60m on clearly different street address -> different branch
    implicit_branch_conflict = (
        core_score >= 0.72
        and distance_m >= 60.0
        and bool(tok_l and tok_r and street_jaccard < 0.35)
    )
    branch_conflict = explicit_branch_conflict or implicit_branch_conflict

    toks_l = [_non_marker_core_tokens(n) for n in names_l]
    toks_r = [_non_marker_core_tokens(n) for n in names_r]
    core_token_jaccard = max(
        ((len(a & b) / len(a | b)) if (a and b) else 0.0 for a in toks_l for b in toks_r),
        default=0.0,
    )
    fl_l = _extract_floor_markers(left)
    fl_r = _extract_floor_markers(right)
    distinct_floors = bool(fl_l and fl_r and fl_l.isdisjoint(fl_r))
    same_building_distinct = (
        not branch_conflict
        and distance_m <= 35.0
        and (
            core_score < 0.45
            or (distinct_floors and (category_score == 0.0 or core_token_jaccard < 0.80))
            or (category_score == 0.0 and (name_score < 0.55 or core_token_jaccard < 0.65))
        )
    )

    # Weighted linear combination + explicit structural adjustments
    combined_name = max(name_score, core_score)
    raw_total = (
        0.52 * combined_name
        + 0.10 * category_score
        + 0.14 * address_score
        + 0.24 * distance_score
    )
    if shared_src:
        raw_total += 0.35
    if distinct_google_id:
        raw_total -= 0.35
    if branch_conflict:
        raw_total -= 0.45
    if same_building_distinct:
        raw_total -= 0.40

    final_score = round(min(1.0, max(0.0, raw_total)), 4)

    reasons: list[str] = []
    cross_border = bool(
        (left.m1_admin_unit_id and right.m1_admin_unit_id and left.m1_admin_unit_id != right.m1_admin_unit_id)
        or (left.district and right.district and left.district.strip().casefold() != right.district.strip().casefold())
    )
    if cross_border:
        reasons.append("cross_border_pair")
    if combined_name >= 0.80:
        reasons.append("high_name_similarity")
    if alias_matched:
        reasons.append("alias_match")
    if distance_m <= 35.0:
        reasons.append("very_close_coordinates")
    if address_score >= 0.70:
        reasons.append("address_overlap")
    if shared_src:
        reasons.append("shared_source_id")
    if distinct_google_id:
        reasons.append("distinct_google_place_id")
    if branch_conflict:
        reasons.append("different_branch_conflict")
    if same_building_distinct:
        reasons.append("same_building_distinct_entity")

    if branch_conflict:
        classification = "different_branch"
    elif same_building_distinct:
        classification = "same_building"
    elif final_score >= config.duplicate_threshold:
        classification = "likely_duplicate"
    elif final_score >= config.review_threshold:
        classification = "needs_review"
    else:
        classification = "distinct"

    return {
        "poi_a_id": min(left.id, right.id),
        "poi_b_id": max(left.id, right.id),
        "distance_m": distance_m,
        "score": final_score,
        "classification": classification,
        "cross_border": cross_border,
        "reasons": reasons,
        "score_breakdown": {
            "name_score": name_score,
            "core_name_score": core_score,
            "alias_matched": alias_matched,
            "category_score": category_score,
            "address_score": address_score,
            "distance_score": distance_score,
            "shared_source_id": shared_src,
            "distinct_google_place_id": distinct_google_id,
            "branch_conflict": branch_conflict,
            "same_building_distinct": same_building_distinct,
        },
    }


def scan_duplicate_candidates(
    db: Session,
    *,
    config: DedupConfig = DedupConfig(),
    persist_to_queue: bool = True,
    include_non_duplicates: bool = False,
) -> list[dict[str, object]]:
    """Block candidates across H3 R9 + gridDisk(k) regardless of ward/district and score them (M1-44, M1-45).

    Never auto-merges any pair; outputs scored candidates and optionally queues them for review.
    """
    pois = db.scalars(
        select(POI)
        .where(~POI.verification_status.in_(("hidden", "rejected")))
        .order_by(POI.id)
    ).all()
    if len(pois) < 2:
        return []

    buckets: dict[str, list[POI]] = defaultdict(list)
    poi_cells: dict[str, str] = {}
    for p in pois:
        cell = p.h3_r9 or latlng_to_h3(p.latitude, p.longitude, PRIMARY_RES)
        poi_cells[p.id] = cell
        buckets[cell].append(p)

    # Ring radius k covering search_radius_m safely across H3 R9 edges (~250m per step)
    k = max(1, int(math.ceil(config.search_radius_m / 250.0)))
    seen_pairs: set[tuple[str, str]] = set()
    candidates: list[dict[str, object]] = []

    for left in pois:
        left_cell = poi_cells[left.id]
        neighbor_cells = grid_disk_cells(left_cell, k)
        for nb_cell in neighbor_cells:
            for right in buckets.get(nb_cell, ()):
                if left.id >= right.id:
                    continue
                pair_key = (left.id, right.id)
                if pair_key in seen_pairs:
                    continue
                seen_pairs.add(pair_key)

                scored = score_poi_pair(left, right, config=config)
                if float(scored["distance_m"]) > config.search_radius_m:
                    continue
                if not include_non_duplicates and scored["classification"] == "distinct":
                    continue
                candidates.append(
                    {
                        **scored,
                        "poi_a": {
                            "id": left.id,
                            "name": left.name,
                            "district": left.district,
                            "admin_unit_id": left.m1_admin_unit_id,
                            "address": left.address,
                            "h3_r9": left_cell,
                        },
                        "poi_b": {
                            "id": right.id,
                            "name": right.name,
                            "district": right.district,
                            "admin_unit_id": right.m1_admin_unit_id,
                            "address": right.address,
                            "h3_r9": poi_cells[right.id],
                        },
                    }
                )

    candidates.sort(key=lambda row: (-float(row["score"]), float(row["distance_m"]), row["poi_a_id"], row["poi_b_id"]))

    if persist_to_queue and candidates:
        existing = {
            (row.poi_a_id, row.poi_b_id): row
            for row in db.scalars(select(POIDuplicateCandidate)).all()
        }
        for item in candidates:
            if item["classification"] in {"distinct", "same_building", "different_branch"} and not include_non_duplicates:
                # Store non-duplicate tricky pairs ONLY if flagged for review or explicitly requested,
                # keeping queue focused on likely_duplicate / needs_review while still returning them in scan output!
                continue
            key = (str(item["poi_a_id"]), str(item["poi_b_id"]))
            row = existing.get(key)
            if row is None:
                row = POIDuplicateCandidate(
                    id=str(uuid4()),
                    poi_a_id=key[0],
                    poi_b_id=key[1],
                    distance_m=float(item["distance_m"]),
                    score=float(item["score"]),
                    classification=str(item["classification"]),
                    reasons=list(item["reasons"]),
                    score_breakdown=dict(item["score_breakdown"]),
                    threshold_version=config.threshold_version,
                    status="open",
                )
                db.add(row)
                existing[key] = row
            elif row.status == "open":
                row.distance_m = float(item["distance_m"])
                row.score = float(item["score"])
                row.classification = str(item["classification"])
                row.reasons = list(item["reasons"])
                row.score_breakdown = dict(item["score_breakdown"])
                row.threshold_version = config.threshold_version
            item["queue_id"] = row.id
            item["queue_status"] = row.status
        db.flush()

    return candidates


def evaluate_labeled_pairs(
    db: Session,
    pairs: list[tuple[str, str, bool]],
    config: DedupConfig = DedupConfig(),
) -> dict[str, object]:
    """Compute Precision, Recall, F1 and confusion matrix on a labeled pair benchmark (M1-45, M1-59)."""
    ids = {pid for a, b, _ in pairs for pid in (a, b)}
    poi_map = {row.id: row for row in db.scalars(select(POI).where(POI.id.in_(ids))).all()} if ids else {}

    tp = fp = tn = fn = 0
    details = []
    for a_id, b_id, actual_dup in pairs:
        left, right = poi_map.get(a_id), poi_map.get(b_id)
        if left is None or right is None:
            raise HTTPException(status_code=404, detail={"code": "POI_NOT_FOUND", "message": f"Missing POI in pair ({a_id}, {b_id})."})
        scored = score_poi_pair(left, right, config=config)
        predicted_dup = (
            float(scored["distance_m"]) <= config.search_radius_m
            and scored["classification"] == "likely_duplicate"
        )
        if predicted_dup and actual_dup:
            tp += 1
        elif predicted_dup and not actual_dup:
            fp += 1
        elif not predicted_dup and not actual_dup:
            tn += 1
        else:
            fn += 1
        details.append(
            {
                "poi_a_id": a_id,
                "poi_b_id": b_id,
                "actual_duplicate": actual_dup,
                "predicted_duplicate": predicted_dup,
                "score": scored["score"],
                "distance_m": scored["distance_m"],
                "classification": scored["classification"],
                "reasons": scored["reasons"],
            }
        )

    precision = round(tp / (tp + fp), 4) if (tp + fp) else 0.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) else 0.0
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) else 0.0
    return {
        "threshold_version": config.threshold_version,
        "duplicate_threshold": config.duplicate_threshold,
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "pairs": details,
    }


def _poi_profile_snapshot(db: Session, poi: POI) -> dict[str, object]:
    exp_ids = list(db.scalars(select(Experience.id).where(Experience.poi_id == poi.id)).all())
    exp_count = len(exp_ids)
    booking_count = (
        db.scalar(select(func.count(Booking.id)).where(Booking.experience_id.in_(exp_ids))) or 0
        if exp_ids
        else 0
    )
    review_count = db.scalar(select(func.count(PlaceReview.id)).where(PlaceReview.poi_id == poi.id)) or 0
    evidences = db.scalars(
        select(Evidence).where(Evidence.target_type == "poi", Evidence.target_id == poi.id)
    ).all()
    return {
        "id": poi.id,
        "name": poi.name,
        "category": poi.category,
        "address": poi.address,
        "district": poi.district,
        "admin_unit_id": poi.m1_admin_unit_id,
        "boundary_version": poi.m1_boundary_version,
        "latitude": poi.latitude,
        "longitude": poi.longitude,
        "h3_r9": poi.h3_r9,
        "verification_status": poi.verification_status,
        "image_urls": poi.image_urls or [],
        "source_url": poi.source_url,
        "source_attribution": poi.source_attribution,
        "experience_count": exp_count,
        "booking_count": booking_count,
        "review_count": review_count,
        "evidence": [
            {
                "id": ev.id,
                "source_uri": ev.source_uri,
                "source_label": ev.source_label,
                "verification_status": ev.verification_status,
            }
            for ev in evidences
        ],
    }


def list_duplicate_queue(
    db: Session,
    *,
    status: str | None = "open",
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, object]]:
    query = select(POIDuplicateCandidate)
    if status:
        query = query.where(POIDuplicateCandidate.status == status)
    rows = db.scalars(
        query.order_by(POIDuplicateCandidate.score.desc(), POIDuplicateCandidate.distance_m.asc())
        .offset(offset)
        .limit(limit)
    ).all()
    poi_ids = {p for r in rows for p in (r.poi_a_id, r.poi_b_id)}
    pois = {p.id: p for p in db.scalars(select(POI).where(POI.id.in_(poi_ids))).all()} if poi_ids else {}
    out = []
    for row in rows:
        a, b = pois.get(row.poi_a_id), pois.get(row.poi_b_id)
        if not a or not b:
            continue
        out.append(
            {
                "id": row.id,
                "status": row.status,
                "distance_m": row.distance_m,
                "score": row.score,
                "classification": row.classification,
                "reasons": row.reasons,
                "score_breakdown": row.score_breakdown,
                "poi_a": {"id": a.id, "name": a.name, "district": a.district, "address": a.address},
                "poi_b": {"id": b.id, "name": b.name, "district": b.district, "address": b.address},
                "reviewed_at": row.reviewed_at,
                "review_note": row.review_note,
            }
        )
    return out


def get_duplicate_candidate_detail(db: Session, candidate_id: str) -> dict[str, object]:
    row = db.get(POIDuplicateCandidate, candidate_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "DUPLICATE_CANDIDATE_NOT_FOUND", "message": "Duplicate candidate not found."})
    a, b = db.get(POI, row.poi_a_id), db.get(POI, row.poi_b_id)
    if a is None or b is None:
        raise HTTPException(status_code=404, detail={"code": "POI_NOT_FOUND", "message": "Referenced POI not found."})
    return {
        "id": row.id,
        "status": row.status,
        "distance_m": row.distance_m,
        "score": row.score,
        "classification": row.classification,
        "reasons": row.reasons,
        "score_breakdown": row.score_breakdown,
        "threshold_version": row.threshold_version,
        "reviewed_by": row.reviewed_by,
        "reviewed_at": row.reviewed_at,
        "review_note": row.review_note,
        "poi_a": _poi_profile_snapshot(db, a),
        "poi_b": _poi_profile_snapshot(db, b),
    }


def merge_duplicate_pois_safe(
    db: Session,
    *,
    keep_id: str,
    duplicate_id: str,
    reason: str,
    actor_id: str,
    candidate_id: str | None = None,
) -> dict[str, object]:
    """Merge duplicate POI into keep POI while preserving bookings, itineraries, sources, and redirect (M1-46)."""
    if keep_id == duplicate_id:
        raise HTTPException(status_code=422, detail={"code": "SAME_POI", "message": "The retained and duplicate POIs must differ."})
    keep = db.get(POI, keep_id)
    duplicate = db.get(POI, duplicate_id)
    if keep is None or duplicate is None:
        raise HTTPException(status_code=404, detail={"code": "POI_NOT_FOUND", "message": "Both POIs must exist."})

    existing_redirect = db.scalar(select(POIRedirect).where(POIRedirect.source_poi_id == duplicate.id))
    if existing_redirect is not None:
        raise HTTPException(status_code=409, detail={"code": "POI_ALREADY_MERGED", "message": "Duplicate POI was already merged."})

    exp_count = db.query(Experience).filter(Experience.poi_id == duplicate.id).update(
        {Experience.poi_id: keep.id}, synchronize_session=False
    )
    stop_count = db.query(ItineraryStop).filter(ItineraryStop.poi_id == duplicate.id).update(
        {ItineraryStop.poi_id: keep.id}, synchronize_session=False
    )

    keep_has_primary = db.scalar(
        select(POIEntrance.id).where(POIEntrance.poi_id == keep.id, POIEntrance.is_primary.is_(True)).limit(1)
    ) is not None
    entrance_count = 0
    for ent in db.scalars(select(POIEntrance).where(POIEntrance.poi_id == duplicate.id)).all():
        ent.poi_id = keep.id
        if keep_has_primary:
            ent.is_primary = False
        entrance_count += 1

    footprint_count = db.query(POIFootprint).filter(POIFootprint.poi_id == duplicate.id).update(
        {POIFootprint.poi_id: keep.id}, synchronize_session=False
    )
    import_cand_count = db.query(PlaceImportCandidate).filter(PlaceImportCandidate.target_poi_id == duplicate.id).update(
        {PlaceImportCandidate.target_poi_id: keep.id}, synchronize_session=False
    )

    # Relink reviews carefully without violating (poi_id, user_id) unique constraint
    existing_review_users = set(
        db.scalars(select(PlaceReview.user_id).where(PlaceReview.poi_id == keep.id, PlaceReview.user_id.is_not(None))).all()
    )
    review_count = 0
    for rev in db.scalars(select(PlaceReview).where(PlaceReview.poi_id == duplicate.id)).all():
        if rev.user_id and rev.user_id in existing_review_users:
            continue
        rev.poi_id = keep.id
        if rev.user_id:
            existing_review_users.add(rev.user_id)
        review_count += 1

    # Relink external ratings without violating (poi_id, source) unique constraint
    existing_ext_sources = set(
        db.scalars(select(PlaceExternalRating.source).where(PlaceExternalRating.poi_id == keep.id)).all()
    )
    ext_rating_count = 0
    for ext in db.scalars(select(PlaceExternalRating).where(PlaceExternalRating.poi_id == duplicate.id)).all():
        if ext.source in existing_ext_sources:
            continue
        ext.poi_id = keep.id
        existing_ext_sources.add(ext.source)
        ext_rating_count += 1

    # Relink Evidence rows & preserve source URLs/attributions on keep POI
    evidence_count = 0
    for ev in db.scalars(select(Evidence).where(Evidence.target_type == "poi", Evidence.target_id == duplicate.id)).all():
        ev.target_id = keep.id
        ev.target_revision = keep.data_revision
        evidence_count += 1

    merged_images = list(dict.fromkeys([*(keep.image_urls or []), *(duplicate.image_urls or [])]))
    if merged_images != (keep.image_urls or []):
        keep.image_urls = merged_images
    merged_tags = list(dict.fromkeys([*(keep.tags or []), *(duplicate.tags or [])]))
    if merged_tags != (keep.tags or []):
        keep.tags = merged_tags
    if not keep.source_url and duplicate.source_url:
        keep.source_url = duplicate.source_url
    if not keep.source_attribution and duplicate.source_attribution:
        keep.source_attribution = duplicate.source_attribution

    keep_details = dict(keep.details or {})
    merged_sources = list(keep_details.get("merged_sources") or [])
    merged_sources.append(
        {
            "from_poi_id": duplicate.id,
            "name": duplicate.name,
            "source_url": duplicate.source_url,
            "source_attribution": duplicate.source_attribution,
        }
    )
    keep_details["merged_sources"] = merged_sources
    keep.details = keep_details

    duplicate.verification_status = "hidden"
    now = datetime.now(timezone.utc)
    relinked_counts = {
        "experiences": exp_count,
        "stops": stop_count,
        "entrances": entrance_count,
        "footprints": footprint_count,
        "import_candidates": import_cand_count,
        "reviews": review_count,
        "external_ratings": ext_rating_count,
        "evidence": evidence_count,
    }

    redirect = POIRedirect(
        id=str(uuid4()),
        source_poi_id=duplicate.id,
        target_poi_id=keep.id,
        duplicate_candidate_id=candidate_id,
        reason=reason.strip(),
        merged_by=actor_id,
        relinked_counts=relinked_counts,
        created_at=now,
    )
    db.add(redirect)

    # Close any open duplicate candidate rows linking these two POIs
    a_id, b_id = min(keep.id, duplicate.id), max(keep.id, duplicate.id)
    for cand in db.scalars(
        select(POIDuplicateCandidate).where(
            POIDuplicateCandidate.poi_a_id == a_id,
            POIDuplicateCandidate.poi_b_id == b_id,
            POIDuplicateCandidate.status == "open",
        )
    ).all():
        cand.status = "merged"
        cand.reviewed_by = actor_id
        cand.reviewed_at = now
        cand.review_note = reason.strip()

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="poi.merged",
            target_type="poi",
            target_id=duplicate.id,
            details={
                "kept_poi_id": keep.id,
                "redirect_id": redirect.id,
                "reason": reason.strip(),
                **relinked_counts,
            },
            created_at=now,
        )
    )
    db.flush()
    notify_catalog_version_change(
        db,
        reason="poi_merged",
        boundary_version=keep.m1_boundary_version,
        changed_poi_ids=[keep.id, duplicate.id],
        actor_id=actor_id,
    )
    return {
        "kept_poi_id": keep.id,
        "hidden_duplicate_id": duplicate.id,
        "redirect_id": redirect.id,
        "experiences_relinked": exp_count,
        "stops_relinked": stop_count,
        **relinked_counts,
    }


def review_duplicate_candidate(
    db: Session,
    *,
    candidate_id: str,
    action: str,
    keep_poi_id: str | None,
    note: str,
    actor_id: str,
) -> dict[str, object]:
    """Reviewer explicitly merges or splits/dismisses a duplicate candidate (M1-46)."""
    row = db.get(POIDuplicateCandidate, candidate_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "DUPLICATE_CANDIDATE_NOT_FOUND", "message": "Duplicate candidate not found."})
    if row.status != "open":
        raise HTTPException(status_code=409, detail={"code": "CANDIDATE_ALREADY_REVIEWED", "message": f"Candidate is already {row.status}."})

    now = datetime.now(timezone.utc)
    if action in {"split_distinct", "dismiss"}:
        row.status = action
        row.reviewed_by = actor_id
        row.reviewed_at = now
        row.review_note = note.strip()
        db.add(
            AuditLog(
                id=str(uuid4()),
                actor_id=actor_id,
                action=f"poi_duplicate.{action}",
                target_type="poi_duplicate_candidate",
                target_id=row.id,
                details={"poi_a_id": row.poi_a_id, "poi_b_id": row.poi_b_id, "note": row.review_note},
                created_at=now,
            )
        )
        db.flush()
        return {"candidate_id": row.id, "status": row.status, "reviewed_at": row.reviewed_at}

    if action == "merge":
        if keep_poi_id not in {row.poi_a_id, row.poi_b_id}:
            raise HTTPException(
                status_code=422,
                detail={"code": "INVALID_KEEP_POI_ID", "message": "keep_poi_id must be either poi_a_id or poi_b_id."},
            )
        dup_id = row.poi_b_id if keep_poi_id == row.poi_a_id else row.poi_a_id
        result = merge_duplicate_pois_safe(
            db,
            keep_id=keep_poi_id,
            duplicate_id=dup_id,
            reason=note,
            actor_id=actor_id,
            candidate_id=row.id,
        )
        return {"candidate_id": row.id, "status": "merged", **result}

    raise HTTPException(status_code=422, detail={"code": "INVALID_ACTION", "message": "Unsupported duplicate review action."})


def resolve_poi_redirect(db: Session, poi_id: str) -> tuple[str, list[str]]:
    """Follow POIRedirect chain safely (max 5 hops) to canonical target POI ID."""
    visited = [poi_id]
    current = poi_id
    for _ in range(5):
        redir = db.scalar(select(POIRedirect).where(POIRedirect.source_poi_id == current))
        if redir is None or redir.target_poi_id in visited:
            break
        current = redir.target_poi_id
        visited.append(current)
    return current, visited[:-1]
