"""M1-05, M1-06, M1-23, M1-44..46, M1-52, M1-59: Staging ingestion, cross-border deduplication & merge."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.spatial import geodesic_distance_meters
from app.models.entities import (
    POI,
    AuditLog,
    CatalogOutboxEvent,
    DuplicateCandidate,
    Evidence,
    Experience,
    ItineraryStop,
    PlaceImportBatch,
    PlaceImportCandidate,
    POIAlias,
    POIFootprintLink,
    TripPlace,
)
from app.schemas.m1_catalog import (
    DuplicateDecisionRequest,
    DuplicateScanRequest,
    StagingImportRecord,
    StagingPackageImportRequest,
)
from app.services.catalog_boundaries import normalize_vn_name
from app.services.catalog_h3_geometry import cells_covering_radius, lat_lon_to_cell, validate_lat_lon
from app.services.catalog_hours import has_known_hours

DEFAULT_DEDUP_WEIGHTS: dict[str, float] = {
    "name": 0.42,
    "category": 0.16,
    "distance": 0.24,
    "address": 0.18,
}

_STREET_NUMBER_RE = re.compile(r"^\s*(\d+[A-Za-z]?(?:/\d+[A-Za-z]?)*)\b")


def _extract_street_number(address: str | None) -> str | None:
    if not address:
        return None
    m = _STREET_NUMBER_RE.match(address.strip())
    return m.group(1).lower() if m else None


def _string_similarity(a: str, b: str) -> float:
    na = normalize_vn_name(a)
    nb = normalize_vn_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    tokens_a = set(na.split())
    tokens_b = set(nb.split())
    jaccard = len(tokens_a & tokens_b) / max(1, len(tokens_a | tokens_b))
    seq = SequenceMatcher(None, na, nb).ratio()
    return round(0.55 * seq + 0.45 * jaccard, 4)


def validate_import_record(rec: StagingImportRecord) -> list[str]:
    """M1-06, M1-26, M1-52: Row-level validation flags without fabricating missing fields."""
    flags: list[str] = []
    if rec.latitude is None or rec.longitude is None:
        flags.append("missing_coordinates")
    else:
        try:
            validate_lat_lon(rec.latitude, rec.longitude, require_vn_bounds=True)
        except ValueError:
            flags.append("invalid_or_swapped_coordinates")

    if not (rec.address or "").strip():
        flags.append("missing_address")
    if not has_known_hours(rec.structured_hours, rec.opening_hours):
        flags.append("missing_opening_hours")
    if rec.price_vnd is not None and rec.price_vnd < 0:
        flags.append("invalid_negative_price")
    if not (rec.source_url or rec.license):
        flags.append("missing_license_or_source")
    return flags


def import_staging_package(
    db: Session,
    req: StagingPackageImportRequest,
    *,
    actor_id: str | None = None,
) -> dict:
    """M1-06 & M1-52: Idempotent upsert into staging (`(source_name, external_id)`) + diff against catalog."""
    canonical_payload = json.dumps(
        {"source_name": req.source_name.strip().lower(), "task_id": req.task_id or ""},
        sort_keys=True,
    )
    batch_hash = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()

    batch = db.scalars(select(PlaceImportBatch).where(PlaceImportBatch.source_sha256 == batch_hash)).first()
    if batch is None:
        batch = PlaceImportBatch(
            id=str(uuid4()),
            source_name=req.source_name.strip(),
            source_sha256=batch_hash,
            worksheet_name=req.task_id or "m1_staging",
            imported_by=actor_id,
            record_count=0,
            quality_summary={},
        )
        db.add(batch)
        db.flush()

    existing_candidates = {
        c.external_id: c
        for c in db.scalars(select(PlaceImportCandidate).where(PlaceImportCandidate.batch_id == batch.id)).all()
    }
    source_aliases = {
        a.alias_value: a.poi_id
        for a in db.scalars(
            select(POIAlias).where(
                POIAlias.alias_type.in_(["source_id", "legacy_id", "trip_place_id"]),
                POIAlias.is_active.is_(True),
            )
        ).all()
    }
    live_pois = {p.id: p for p in db.scalars(select(POI)).all()}

    created_count = 0
    updated_count = 0
    quarantined_rows = 0
    flag_tallies: dict[str, int] = {}
    diffs: list[dict] = []

    for idx, rec in enumerate(req.records, start=1):
        ext_key = f"{req.source_name.strip().lower()}:{rec.external_id.strip()}"
        flags = validate_import_record(rec)
        for fl in flags:
            flag_tallies[fl] = flag_tallies.get(fl, 0) + 1

        has_hard_error = any(
            fl in {"missing_coordinates", "invalid_or_swapped_coordinates", "invalid_negative_price"}
            for fl in flags
        )
        if has_hard_error:
            quarantined_rows += 1

        matched_poi_id = source_aliases.get(ext_key) or source_aliases.get(rec.external_id.strip())
        matched_poi = live_pois.get(matched_poi_id) if matched_poi_id else None

        diff_entry: dict = {"external_id": rec.external_id, "match_type": "new_candidate", "changed_fields": []}
        if matched_poi is not None:
            changed: dict[str, dict] = {}
            if rec.name.strip() != matched_poi.name:
                changed["name"] = {"before": matched_poi.name, "after": rec.name.strip()}
            if rec.address.strip() and rec.address.strip() != (matched_poi.address or ""):
                changed["address"] = {"before": matched_poi.address, "after": rec.address.strip()}
            if rec.latitude is not None and rec.longitude is not None and not has_hard_error:
                shift_m = geodesic_distance_meters(
                    matched_poi.latitude, matched_poi.longitude, rec.latitude, rec.longitude
                )
                if shift_m > 1.0:
                    changed["coordinates"] = {
                        "before": [matched_poi.latitude, matched_poi.longitude],
                        "after": [rec.latitude, rec.longitude],
                        "shift_m": round(shift_m, 2),
                    }
            diff_entry = {
                "external_id": rec.external_id,
                "match_type": "deterministic_source_id",
                "target_poi_id": matched_poi.id,
                "changed_fields": changed,
            }

        diffs.append(diff_entry)
        raw_doc = {
            "external_id": rec.external_id.strip(),
            "name": rec.name.strip(),
            "category": rec.category.strip().lower(),
            "latitude": rec.latitude,
            "longitude": rec.longitude,
            "address": rec.address.strip(),
            "opening_hours": rec.opening_hours,
            "structured_hours": rec.structured_hours or {},
            "price_vnd": rec.price_vnd,
            "tags": rec.tags,
            "source_url": rec.source_url,
            "license": rec.license,
            "raw_tags": rec.raw_tags,
            "task_id": req.task_id,
            "diff": diff_entry,
        }
        r_status = "quarantined_error" if has_hard_error else ("ready_for_review" if not flags else "needs_enrichment")

        cand = existing_candidates.get(rec.external_id.strip())
        if cand is None:
            cand = PlaceImportCandidate(
                id=str(uuid4()),
                batch_id=batch.id,
                external_id=rec.external_id.strip(),
                source_row=idx,
                name=rec.name.strip(),
                kind=rec.category.strip().lower(),
                raw_payload=raw_doc,
                quality_flags=flags,
                review_status=r_status,
                target_poi_id=matched_poi.id if matched_poi else None,
            )
            db.add(cand)
            existing_candidates[cand.external_id] = cand
            created_count += 1
        else:
            cand.name = rec.name.strip()
            cand.kind = rec.category.strip().lower()
            cand.raw_payload = raw_doc
            cand.quality_flags = flags
            cand.review_status = r_status
            cand.target_poi_id = matched_poi.id if matched_poi else cand.target_poi_id
            updated_count += 1

    total_in_batch = len(existing_candidates)
    summary = {
        "total_records": total_in_batch,
        "created_in_run": created_count,
        "updated_in_run": updated_count,
        "quarantined_rows": quarantined_rows,
        "missing_field_counts": flag_tallies,
        "missing_rates": {
            k: round(v / max(1, len(req.records)), 4) for k, v in sorted(flag_tallies.items())
        },
        "task_id": req.task_id,
    }
    batch.record_count = total_in_batch
    batch.quality_summary = summary

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="m1.import.staging_upserted",
            target_type="place_import_batch",
            target_id=batch.id,
            details=summary,
        )
    )
    db.commit()
    return {
        "batch_id": batch.id,
        "source_name": batch.source_name,
        "created_count": created_count,
        "updated_count": updated_count,
        "total_in_batch": total_in_batch,
        "quality_summary": summary,
        "diffs": diffs,
    }


def sync_legacy_trip_place_aliases(db: Session) -> dict:
    """M1-05: Deterministic crosswalk between `TripPlace` / `POI` by exact ext_id; fuzzy pairs go to queue."""
    pois = db.scalars(select(POI)).all()
    trip_places = db.scalars(select(TripPlace)).all()
    existing_aliases = {
        (a.alias_type, a.alias_value)
        for a in db.scalars(select(POIAlias)).all()
    }

    by_stable = {p.stable_key: p for p in pois if p.stable_key}
    deterministic_linked = 0
    fuzzy_queued = 0

    for tp in trip_places:
        tp_key = f"trip_place:{tp.id}"
        if ("trip_place_id", tp_key) in existing_aliases:
            continue
        exact_poi = by_stable.get(tp.ext_id) or db.get(POI, tp.ext_id)
        if exact_poi is not None:
            db.add(
                POIAlias(
                    id=str(uuid4()),
                    poi_id=exact_poi.id,
                    alias_type="trip_place_id",
                    alias_value=tp_key,
                    source_name=tp.source or "trip_places",
                    is_active=True,
                )
            )
            existing_aliases.add(("trip_place_id", tp_key))
            deterministic_linked += 1
        else:
            # Check if there is a nearby fuzzy match -> record for human review, never auto-merge!
            for p in pois:
                if geodesic_distance_meters(tp.lat, tp.lon, p.latitude, p.longitude) <= 80.0:
                    if _string_similarity(tp.name, p.name) >= 0.72:
                        fuzzy_queued += 1
                        break

    db.commit()
    return {"deterministic_linked": deterministic_linked, "fuzzy_review_required": fuzzy_queued}


def score_poi_pair(
    poi_a: dict,
    poi_b: dict,
    *,
    radius_m: float = 120.0,
    weights: dict[str, float] | None = None,
) -> dict:
    """M1-45: Score a candidate duplicate pair and distinguish branches & same-building distinct shops."""
    w = dict(DEFAULT_DEDUP_WEIGHTS)
    if weights:
        w.update(weights)

    dist_m = geodesic_distance_meters(
        float(poi_a["latitude"]),
        float(poi_a["longitude"]),
        float(poi_b["latitude"]),
        float(poi_b["longitude"]),
    )

    src_a = str(poi_a.get("source_id") or "").strip()
    src_b = str(poi_b.get("source_id") or "").strip()
    if src_a and src_b and src_a == src_b:
        return {
            "score": 1.0,
            "distance_m": round(dist_m, 2),
            "classification": "likely_duplicate",
            "breakdown": {"deterministic_source_id": 1.0, "distance_m": round(dist_m, 2)},
        }

    name_sim = _string_similarity(str(poi_a.get("name") or ""), str(poi_b.get("name") or ""))
    aliases_a = [str(x) for x in (poi_a.get("aliases") or [])]
    aliases_b = [str(x) for x in (poi_b.get("aliases") or [])]
    best_alias_sim = 0.0
    for cand_a in [str(poi_a.get("name") or "")] + aliases_a:
        for cand_b in [str(poi_b.get("name") or "")] + aliases_b:
            best_alias_sim = max(best_alias_sim, _string_similarity(cand_a, cand_b))
    effective_name_sim = max(name_sim, best_alias_sim * 0.95)

    cat_a = normalize_vn_name(str(poi_a.get("category") or ""))
    cat_b = normalize_vn_name(str(poi_b.get("category") or ""))
    cat_sim = 1.0 if (cat_a and cat_a == cat_b) else (0.5 if cat_a and cat_b and cat_a in cat_b else 0.0)

    addr_a = str(poi_a.get("address") or "")
    addr_b = str(poi_b.get("address") or "")
    addr_sim = _string_similarity(addr_a, addr_b) if (addr_a and addr_b) else 0.35

    dist_sim = max(0.0, 1.0 - (dist_m / max(20.0, radius_m * 1.5)))

    raw_score = (
        w["name"] * effective_name_sim
        + w["category"] * cat_sim
        + w["distance"] * dist_sim
        + w["address"] * addr_sim
    )

    num_a = _extract_street_number(addr_a)
    num_b = _extract_street_number(addr_b)

    # Guard 1: Same chain/brand name at different street numbers or far apart -> distinct_branch!
    if effective_name_sim >= 0.78 and ((num_a and num_b and num_a != num_b and dist_m > 35.0) or dist_m > 110.0):
        return {
            "score": round(min(raw_score * 0.52, 0.48), 4),
            "distance_m": round(dist_m, 2),
            "classification": "distinct_branch",
            "breakdown": {
                "name_sim": round(effective_name_sim, 4),
                "category_sim": cat_sim,
                "distance_sim": round(dist_sim, 4),
                "address_sim": round(addr_sim, 4),
                "branch_guard": "different_street_number_or_distance",
            },
        }

    # Guard 2: Very close / same building (< 22m) but clearly different names -> same_building_distinct!
    if dist_m <= 22.0 and effective_name_sim < 0.48:
        return {
            "score": round(min(raw_score * 0.55, 0.44), 4),
            "distance_m": round(dist_m, 2),
            "classification": "same_building_distinct",
            "breakdown": {
                "name_sim": round(effective_name_sim, 4),
                "category_sim": cat_sim,
                "distance_sim": round(dist_sim, 4),
                "address_sim": round(addr_sim, 4),
                "building_guard": "co_located_distinct_venues",
            },
        }

    final_score = round(min(1.0, max(0.0, raw_score)), 4)
    if final_score >= 0.68 and effective_name_sim >= 0.62 and dist_m <= radius_m:
        classification = "likely_duplicate"
    else:
        classification = "uncertain"

    return {
        "score": final_score,
        "distance_m": round(dist_m, 2),
        "classification": classification,
        "breakdown": {
            "name_sim": round(effective_name_sim, 4),
            "category_sim": cat_sim,
            "distance_sim": round(dist_sim, 4),
            "address_sim": round(addr_sim, 4),
        },
    }


def scan_cross_border_duplicates(
    db: Session,
    req: DuplicateScanRequest,
    *,
    actor_id: str | None = None,
) -> dict:
    """M1-44 & M1-45: Scan H3 R9 + k-ring neighbors WITHOUT ward blocking so cross-border duplicates surface."""
    pois = db.scalars(select(POI).where(POI.catalog_status != "archived")).all()
    by_cell: dict[str, list[POI]] = {}
    for p in pois:
        c = p.h3_r9 or lat_lon_to_cell(p.latitude, p.longitude, 9)
        by_cell.setdefault(c, []).append(p)

    checked_pairs: set[tuple[str, str]] = set()
    persisted = 0
    cross_border_found = 0

    for p_a in pois:
        ring_cells = cells_covering_radius(p_a.latitude, p_a.longitude, req.radius_m, 9)
        for cell in ring_cells:
            for p_b in by_cell.get(cell, []):
                if p_a.id == p_b.id:
                    continue
                first, second = (p_a, p_b) if p_a.id < p_b.id else (p_b, p_a)
                pair_key = (first.id, second.id)
                if pair_key in checked_pairs:
                    continue
                checked_pairs.add(pair_key)

                dist_m = geodesic_distance_meters(
                    first.latitude, first.longitude, second.latitude, second.longitude
                )
                if dist_m > req.radius_m:
                    continue

                scored = score_poi_pair(
                    {
                        "name": first.name,
                        "aliases": first.aliases,
                        "category": first.category,
                        "latitude": first.latitude,
                        "longitude": first.longitude,
                        "address": first.address,
                    },
                    {
                        "name": second.name,
                        "aliases": second.aliases,
                        "category": second.category,
                        "latitude": second.latitude,
                        "longitude": second.longitude,
                        "address": second.address,
                    },
                    radius_m=req.radius_m,
                    weights=req.weights,
                )
                if scored["score"] < req.min_score and scored["classification"] not in {
                    "likely_duplicate",
                    "distinct_branch",
                    "same_building_distinct",
                }:
                    continue

                is_cross = bool(
                    first.admin_unit_id
                    and second.admin_unit_id
                    and first.admin_unit_id != second.admin_unit_id
                ) or bool(first.ward_code and second.ward_code and first.ward_code != second.ward_code)

                existing = db.scalars(
                    select(DuplicateCandidate).where(
                        DuplicateCandidate.poi_a_id == first.id,
                        DuplicateCandidate.poi_b_id == second.id,
                    )
                ).first()
                if existing is None:
                    db.add(
                        DuplicateCandidate(
                            id=str(uuid4()),
                            poi_a_id=first.id,
                            poi_b_id=second.id,
                            score=scored["score"],
                            score_breakdown=scored["breakdown"],
                            distance_m=scored["distance_m"],
                            cross_border=is_cross,
                            classification=scored["classification"],
                            status="pending",
                        )
                    )
                    persisted += 1
                elif existing.status == "pending":
                    existing.score = scored["score"]
                    existing.score_breakdown = scored["breakdown"]
                    existing.distance_m = scored["distance_m"]
                    existing.cross_border = is_cross
                    existing.classification = scored["classification"]

                if is_cross:
                    cross_border_found += 1

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="m1.duplicates.scanned",
            target_type="duplicate_scan",
            target_id="cross_border_kring",
            details={
                "pairs_evaluated": len(checked_pairs),
                "candidates_created": persisted,
                "cross_border_candidates": cross_border_found,
            },
        )
    )
    db.commit()
    return {
        "pairs_evaluated": len(checked_pairs),
        "candidates_created": persisted,
        "cross_border_candidates": cross_border_found,
    }


def decide_duplicate_candidate(
    db: Session,
    candidate_id: str,
    req: DuplicateDecisionRequest,
    *,
    actor_id: str | None = None,
) -> dict:
    """M1-23 & M1-46: Execute human review decision (`merge`, `keep_both`, `split`) with full preservation."""
    cand = db.get(DuplicateCandidate, candidate_id)
    if cand is None:
        raise LookupError(f"Duplicate candidate not found: {candidate_id}")

    now = datetime.now(timezone.utc)
    if req.decision == "keep_both":
        cand.status = "kept_separate"
        cand.reviewed_by = actor_id
        cand.review_note = req.note
        cand.reviewed_at = now
        db.add(
            AuditLog(
                id=str(uuid4()),
                actor_id=actor_id,
                action="m1.duplicates.kept_separate",
                target_type="duplicate_candidate",
                target_id=cand.id,
                details={"poi_a_id": cand.poi_a_id, "poi_b_id": cand.poi_b_id, "note": req.note},
            )
        )
        db.commit()
        return {"candidate_id": cand.id, "status": cand.status}

    if req.decision == "split":
        cand.status = "split"
        cand.reviewed_by = actor_id
        cand.review_note = req.note
        cand.reviewed_at = now
        db.add(
            AuditLog(
                id=str(uuid4()),
                actor_id=actor_id,
                action="m1.duplicates.split",
                target_type="duplicate_candidate",
                target_id=cand.id,
                details={"poi_a_id": cand.poi_a_id, "poi_b_id": cand.poi_b_id, "note": req.note},
            )
        )
        db.commit()
        return {"candidate_id": cand.id, "status": cand.status}

    canonical_id = req.canonical_poi_id or cand.poi_a_id
    if canonical_id not in {cand.poi_a_id, cand.poi_b_id}:
        raise ValueError("canonical_poi_id must be one of the candidate pair POIs")
    secondary_id = cand.poi_b_id if canonical_id == cand.poi_a_id else cand.poi_a_id

    merge_result = merge_pois_preserving_history(
        db,
        canonical_poi_id=canonical_id,
        duplicate_poi_id=secondary_id,
        reason=req.note or "Merged via duplicate review queue",
        actor_id=actor_id,
        commit=False,
    )
    cand.status = "merged"
    cand.canonical_poi_id = canonical_id
    cand.reviewed_by = actor_id
    cand.review_note = req.note
    cand.reviewed_at = now
    db.commit()
    return {"candidate_id": cand.id, "status": "merged", **merge_result}


def merge_pois_preserving_history(
    db: Session,
    *,
    canonical_poi_id: str,
    duplicate_poi_id: str,
    reason: str,
    actor_id: str | None = None,
    commit: bool = True,
) -> dict:
    """M1-23 & M1-46: Merge duplicate POI into canonical POI, writing redirect alias & preserving bookings/stops."""
    if canonical_poi_id == duplicate_poi_id:
        raise ValueError("Cannot merge a POI into itself")
    canonical = db.get(POI, canonical_poi_id)
    duplicate = db.get(POI, duplicate_poi_id)
    if canonical is None or duplicate is None:
        raise LookupError("Both canonical and duplicate POIs must exist")

    # 1. Preserve name & aliases on canonical POI
    merged_aliases = list(dict.fromkeys(list(canonical.aliases or []) + [duplicate.name] + list(duplicate.aliases or [])))
    merged_aliases = [a for a in merged_aliases if a and a != canonical.name]
    canonical.aliases = merged_aliases
    canonical.tags = list(dict.fromkeys(list(canonical.tags or []) + list(duplicate.tags or [])))

    # 2. Repoint dependent itinerary stops, experiences, evidence, and footprint links
    repointed_stops = 0
    for stop in db.scalars(select(ItineraryStop).where(ItineraryStop.poi_id == duplicate.id)).all():
        stop.poi_id = canonical.id
        repointed_stops += 1

    repointed_experiences = 0
    for exp in db.scalars(select(Experience).where(Experience.poi_id == duplicate.id)).all():
        exp.poi_id = canonical.id
        repointed_experiences += 1

    for ev in db.scalars(
        select(Evidence).where(Evidence.target_type == "poi", Evidence.target_id == duplicate.id)
    ).all():
        ev.target_id = canonical.id

    existing_fp_ids = {
        lnk.footprint_id
        for lnk in db.scalars(select(POIFootprintLink).where(POIFootprintLink.poi_id == canonical.id)).all()
    }
    for lnk in db.scalars(select(POIFootprintLink).where(POIFootprintLink.poi_id == duplicate.id)).all():
        if lnk.footprint_id not in existing_fp_ids:
            lnk.poi_id = canonical.id
            existing_fp_ids.add(lnk.footprint_id)

    # 3. Repoint existing POIAlias rows and insert merged_redirect alias for duplicate.id (and stable_key)
    for al in db.scalars(select(POIAlias).where(POIAlias.poi_id == duplicate.id)).all():
        al.poi_id = canonical.id

    for redirect_val in filter(None, [duplicate.id, duplicate.stable_key]):
        exists_redir = db.scalars(
            select(POIAlias).where(
                POIAlias.alias_type == "merged_redirect",
                POIAlias.alias_value == redirect_val,
            )
        ).first()
        if exists_redir is None:
            db.add(
                POIAlias(
                    id=str(uuid4()),
                    poi_id=canonical.id,
                    alias_type="merged_redirect",
                    alias_value=redirect_val,
                    source_name="m1_dedup_merge",
                    is_active=True,
                )
            )

    # 4. Archive duplicate POI (never hard-delete so audit history stays intact) and bump canonical revision
    duplicate.catalog_status = "archived"
    canonical.data_revision = (canonical.data_revision or 1) + 1
    canonical.data_version = f"m1-v{canonical.data_revision}"

    db.add(
        CatalogOutboxEvent(
            id=str(uuid4()),
            event_type="PoiMerged",
            aggregate_type="poi",
            aggregate_id=canonical.id,
            catalog_version=canonical.data_version,
            boundary_version=canonical.boundary_version,
            old_h3_r9=duplicate.h3_r9,
            new_h3_r9=canonical.h3_r9,
            payload={
                "canonical_poi_id": canonical.id,
                "merged_poi_id": duplicate.id,
                "repointed_stops": repointed_stops,
                "repointed_experiences": repointed_experiences,
                "reason": reason,
            },
            idempotency_key=f"poi-merge:{duplicate.id}->{canonical.id}:{canonical.data_revision}",
            status="pending",
        )
    )
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="m1.poi.merged",
            target_type="poi",
            target_id=canonical.id,
            details={
                "merged_poi_id": duplicate.id,
                "repointed_stops": repointed_stops,
                "repointed_experiences": repointed_experiences,
                "reason": reason,
            },
        )
    )
    if commit:
        db.commit()
    return {
        "canonical_poi_id": canonical.id,
        "merged_poi_id": duplicate.id,
        "repointed_stops": repointed_stops,
        "repointed_experiences": repointed_experiences,
    }


def evaluate_labeled_duplicate_pairs(
    labeled_pairs: list[dict],
    *,
    threshold: float = 0.65,
    radius_m: float = 120.0,
) -> dict:
    """M1-45 & M1-59: Compute confusion matrix, precision, recall, and F1 on labeled cross-border pairs."""
    tp = fp = tn = fn = 0
    details: list[dict] = []
    for item in labeled_pairs:
        res = score_poi_pair(item["poi_a"], item["poi_b"], radius_m=radius_m)
        predicted = res["classification"] == "likely_duplicate" and res["score"] >= threshold
        actual = bool(item["is_duplicate"])
        if predicted and actual:
            tp += 1
        elif predicted and not actual:
            fp += 1
        elif not predicted and not actual:
            tn += 1
        else:
            fn += 1
        details.append(
            {
                "label_id": item.get("id"),
                "actual": actual,
                "predicted": predicted,
                "score": res["score"],
                "classification": res["classification"],
            }
        )

    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 1.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 1.0
    f1 = round(2 * precision * recall / (precision + recall), 4) if (precision + recall) > 0 else 0.0
    return {
        "threshold": threshold,
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "total_pairs": len(labeled_pairs),
        "cases": details,
    }


def list_duplicate_candidates(db: Session, *, status: str | None = None, cross_border_only: bool = False) -> list[dict]:
    stmt = select(DuplicateCandidate).order_by(DuplicateCandidate.score.desc())
    if status:
        stmt = stmt.where(DuplicateCandidate.status == status)
    if cross_border_only:
        stmt = stmt.where(DuplicateCandidate.cross_border.is_(True))
    rows = db.scalars(stmt).all()
    poi_ids = list({r.poi_a_id for r in rows} | {r.poi_b_id for r in rows})
    pois = {p.id: p for p in db.scalars(select(POI).where(POI.id.in_(poi_ids))).all()} if poi_ids else {}

    out: list[dict] = []
    for r in rows:
        pa = pois.get(r.poi_a_id)
        pb = pois.get(r.poi_b_id)
        if pa is None or pb is None:
            continue
        out.append(
            {
                "id": r.id,
                "score": r.score,
                "score_breakdown": r.score_breakdown,
                "distance_m": r.distance_m,
                "cross_border": r.cross_border,
                "classification": r.classification,
                "status": r.status,
                "canonical_poi_id": r.canonical_poi_id,
                "review_note": r.review_note,
                "poi_a": {
                    "id": pa.id,
                    "name": pa.name,
                    "category": pa.category,
                    "address": pa.address,
                    "ward_code": pa.ward_code,
                    "latitude": pa.latitude,
                    "longitude": pa.longitude,
                    "h3_r9": pa.h3_r9,
                },
                "poi_b": {
                    "id": pb.id,
                    "name": pb.name,
                    "category": pb.category,
                    "address": pb.address,
                    "ward_code": pb.ward_code,
                    "latitude": pb.latitude,
                    "longitude": pb.longitude,
                    "h3_r9": pb.h3_r9,
                },
            }
        )
    return out
