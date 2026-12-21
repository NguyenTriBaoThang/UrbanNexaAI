"""M1 POI quality scoring, H3 R9 spatial coverage, versioned KPI periods, and MapOps reporting (M1-53..56)."""

from __future__ import annotations

import csv
import io
import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.admin_geo_entities import (
    H3CellEligibilityOverride,
    KPIAdjustmentLog,
    KPILeaderboardEntry,
    KPIPeriod,
    KPIRewardClaim,
    M1AdministrativeUnit,
    M1AdminH3Lookup,
    MapStagingRow,
    MapWorkPackage,
    POIAdminSnapshot,
    POIDuplicateCandidate,
    POIQualitySnapshot,
)
from app.models.entities import AuditLog, Evidence, POI, POIEntrance, POIFootprint
from app.schemas.catalog_admin import (
    H3EligibilityUpdateRequest,
    KPIAdjustmentRequest,
    KPIPeriodCreateRequest,
)
from app.services.catalog.h3_service import PRIMARY_RES, cell_boundary_geojson, latlng_to_h3, validate_h3_cell
from app.services.evidence_service import REQUIRED_FIELDS, covered_fields, is_current_and_unexpired

QUALITY_FORMULA_VERSION = "poi-q-v1"
KPI_FORMULA_VERSION = "kpi-v1"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fail(code: str, message: str, status_code: int = 409, **extra: Any) -> None:
    raise HTTPException(status_code=status_code, detail={"code": code, "message": message, **extra})


def _is_https_url(value: str | None) -> bool:
    if not value or not value.strip():
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password


def score_poi_quality(
    db: Session,
    poi: POI,
    *,
    boundary_version: str | None = None,
    now: datetime | None = None,
    evidences: list[Evidence] | None = None,
    snap: POIAdminSnapshot | None = None,
    has_entrance: bool | None = None,
    has_footprint: bool | None = None,
) -> dict[str, Any]:
    """Compute transparent versioned quality score (0..100) and strict verified eligibility (M1-53).

    Records lacking required fields or current verified evidence can NEVER count as verified.
    """
    ref_now = now or _now()
    if evidences is None:
        evidences = list(
            db.scalars(
                select(Evidence).where(
                    Evidence.target_type == "poi",
                    Evidence.target_id == poi.id,
                    Evidence.target_revision == poi.data_revision,
                )
            ).all()
        )
    if has_entrance is None:
        has_entrance = (
            db.scalar(select(POIEntrance.id).where(POIEntrance.poi_id == poi.id).limit(1)) is not None
        )
    if has_footprint is None:
        has_footprint = (
            db.scalar(select(POIFootprint.id).where(POIFootprint.poi_id == poi.id).limit(1)) is not None
        )
    if snap is None and boundary_version:
        snap = db.scalar(
            select(POIAdminSnapshot).where(
                POIAdminSnapshot.poi_id == poi.id,
                POIAdminSnapshot.boundary_version == boundary_version,
            )
        )

    # 1. Completeness (25 pts)
    comp_pts = 0.0
    if (poi.name or "").strip():
        comp_pts += 5.0
    if (poi.address or "").strip():
        comp_pts += 5.0
    if (poi.category or "").strip():
        comp_pts += 4.0
    if (poi.description or "").strip():
        comp_pts += 4.0
    if (poi.opening_hours or "").strip():
        comp_pts += 3.0
    if poi.image_urls:
        comp_pts += 2.0
    if poi.tags:
        comp_pts += 2.0

    # 2. Source credibility (20 pts)
    has_https_source = _is_https_url(poi.source_url) or any(
        _is_https_url(ev.source_uri) for ev in evidences
    )
    source_pts = 0.0
    if has_https_source:
        source_pts += 12.0
    if (poi.source_attribution or "").strip() or any((ev.source_label or "").strip() for ev in evidences):
        source_pts += 5.0
    if any(ev.source_type in {"official_website", "government_registry", "partner_direct"} for ev in evidences):
        source_pts += 3.0

    # 3. Coordinate & spatial integrity (15 pts)
    coords_valid = (
        math.isfinite(poi.latitude)
        and math.isfinite(poi.longitude)
        and -90.0 <= poi.latitude <= 90.0
        and -180.0 <= poi.longitude <= 180.0
        and not (poi.latitude == 0.0 and poi.longitude == 0.0)
    )
    coord_pts = 0.0
    if coords_valid:
        coord_pts += 7.0
    if poi.h3_r9:
        coord_pts += 3.0
    assign_status = snap.assignment_status if snap else poi.admin_assignment_status
    if assign_status == "assigned":
        coord_pts += 3.0
    if has_entrance or has_footprint:
        coord_pts += 2.0

    # 4. Evidence coverage & unexpired status (15 pts)
    verified_current_ev = [
        ev
        for ev in evidences
        if ev.verification_status == "verified" and is_current_and_unexpired(ev, ref_now)
    ]
    covered = covered_fields(verified_current_ev)
    coverage_ratio = len(covered & REQUIRED_FIELDS["poi"]) / len(REQUIRED_FIELDS["poi"])
    any_unexpired = any(is_current_and_unexpired(ev, ref_now) for ev in evidences)
    evidence_pts = round(12.0 * coverage_ratio + (3.0 if any_unexpired and verified_current_ev else 0.0), 2)

    # 5. Freshness (15 pts)
    observed_times = [ev.observed_at for ev in verified_current_ev if ev.observed_at is not None]
    ref_time = max(observed_times) if observed_times else poi.updated_at
    if ref_time and ref_time.tzinfo is None:
        ref_time = ref_time.replace(tzinfo=timezone.utc)
    age_days = max(0.0, (ref_now - ref_time).total_seconds() / 86400.0) if ref_time else 365.0
    if age_days <= 30.0:
        freshness_pts = 15.0
    elif age_days <= 90.0:
        freshness_pts = 12.0
    elif age_days <= 180.0:
        freshness_pts = 8.0
    else:
        freshness_pts = 3.0

    # 6. Verification status (10 pts)
    status_pts = {
        "verified": 10.0,
        "pending": 4.0,
        "simulated": 2.0,
        "draft": 1.0,
        "rejected": 0.0,
        "hidden": 0.0,
    }.get(poi.verification_status, 0.0)

    # Missing strict requirements guard ("hồ sơ thiếu trường/nguồn không được tính như đã xác minh")
    missing_reqs: list[str] = []
    if not (poi.name or "").strip():
        missing_reqs.append("missing_name")
    if not (poi.address or "").strip():
        missing_reqs.append("missing_address")
    if not (poi.category or "").strip():
        missing_reqs.append("missing_category")
    if not coords_valid:
        missing_reqs.append("invalid_coordinates")
    if not has_https_source:
        missing_reqs.append("missing_https_source")
    if not verified_current_ev or not REQUIRED_FIELDS["poi"].issubset(covered):
        missing_reqs.append("missing_current_verified_evidence")

    raw_total = round(comp_pts + source_pts + coord_pts + evidence_pts + freshness_pts + status_pts, 2)
    eligible_for_verified = len(missing_reqs) == 0
    if not eligible_for_verified:
        # Cap incomplete profiles below verified grade
        raw_total = min(raw_total, 59.0)
    counted_as_verified = poi.verification_status == "verified" and eligible_for_verified

    return {
        "poi_id": poi.id,
        "poi_name": poi.name,
        "verification_status": poi.verification_status,
        "formula_version": QUALITY_FORMULA_VERSION,
        "boundary_version": boundary_version,
        "total_score": raw_total,
        "normalized_score": round(raw_total / 100.0, 4),
        "eligible_for_verified": eligible_for_verified,
        "counted_as_verified": counted_as_verified,
        "missing_requirements": missing_reqs,
        "components": {
            "completeness": {"score": round(comp_pts, 2), "max": 25.0},
            "source": {"score": round(source_pts, 2), "max": 20.0},
            "coordinates": {"score": round(coord_pts, 2), "max": 15.0},
            "evidence": {"score": round(evidence_pts, 2), "max": 15.0},
            "freshness": {"score": round(freshness_pts, 2), "max": 15.0, "age_days": round(age_days, 1)},
            "status": {"score": round(status_pts, 2), "max": 10.0},
        },
        "computed_at": ref_now,
    }


def evaluate_catalog_quality(
    db: Session,
    *,
    boundary_version: str | None = None,
    persist: bool = True,
) -> list[dict[str, Any]]:
    """Compute quality breakdown for all active/pending/draft POIs (M1-53)."""
    now = _now()
    pois = db.scalars(
        select(POI).where(~POI.verification_status.in_(("hidden", "rejected"))).order_by(POI.name)
    ).all()
    if not pois:
        return []
    poi_ids = [p.id for p in pois]
    ev_by_poi: dict[str, list[Evidence]] = defaultdict(list)
    for ev in db.scalars(
        select(Evidence).where(Evidence.target_type == "poi", Evidence.target_id.in_(poi_ids))
    ).all():
        if ev.target_id:
            ev_by_poi[ev.target_id].append(ev)
    ent_ids = set(db.scalars(select(POIEntrance.poi_id).where(POIEntrance.poi_id.in_(poi_ids))).all())
    fp_ids = set(db.scalars(select(POIFootprint.poi_id).where(POIFootprint.poi_id.in_(poi_ids))).all())
    snaps = (
        {
            s.poi_id: s
            for s in db.scalars(
                select(POIAdminSnapshot).where(
                    POIAdminSnapshot.boundary_version == boundary_version,
                    POIAdminSnapshot.poi_id.in_(poi_ids),
                )
            ).all()
        }
        if boundary_version
        else {}
    )

    ver_key = boundary_version or "none"
    existing_snaps = (
        {
            row.poi_id: row
            for row in db.scalars(
                select(POIQualitySnapshot).where(
                    POIQualitySnapshot.formula_version == QUALITY_FORMULA_VERSION,
                    POIQualitySnapshot.boundary_version == ver_key,
                )
            ).all()
        }
        if persist
        else {}
    )

    results: list[dict[str, Any]] = []
    for p in pois:
        matched_ev = [e for e in ev_by_poi.get(p.id, ()) if e.target_revision == p.data_revision]
        scored = score_poi_quality(
            db,
            p,
            boundary_version=boundary_version,
            now=now,
            evidences=matched_ev,
            snap=snaps.get(p.id),
            has_entrance=p.id in ent_ids,
            has_footprint=p.id in fp_ids,
        )
        results.append(scored)
        if persist:
            snap_row = existing_snaps.get(p.id)
            if snap_row is None:
                snap_row = POIQualitySnapshot(
                    id=str(uuid4()),
                    poi_id=p.id,
                    formula_version=QUALITY_FORMULA_VERSION,
                    boundary_version=ver_key,
                )
                db.add(snap_row)
            snap_row.total_score = float(scored["total_score"])
            snap_row.normalized_score = float(scored["normalized_score"])
            snap_row.eligible_for_verified = bool(scored["eligible_for_verified"])
            snap_row.counted_as_verified = bool(scored["counted_as_verified"])
            snap_row.components = dict(scored["components"])
            snap_row.missing_requirements = list(scored["missing_requirements"])
            snap_row.computed_at = now
    if persist:
        db.flush()
    return results


# ---------------------------------------------------------------------------
# M1-54: Spatial Coverage & Eligible Hex Denominator (No Double Counting)
# ---------------------------------------------------------------------------


def set_h3_cell_eligibility(
    db: Session,
    payload: H3EligibilityUpdateRequest,
    *,
    actor_id: str,
) -> dict[str, Any]:
    """Exclude or re-include an H3 R9 cell in a boundary_version's coverage denominator with reason (M1-54)."""
    try:
        cell = validate_h3_cell(payload.cell, expected_res=PRIMARY_RES)
    except ValueError as exc:
        _fail("INVALID_H3_CELL", str(exc), 422)

    unit_scope = payload.unit_id or "*"
    if payload.unit_id:
        unit = db.get(M1AdministrativeUnit, payload.unit_id)
        if unit is None or unit.version != payload.boundary_version:
            _fail(
                "ADMIN_UNIT_NOT_FOUND",
                f"Unit {payload.unit_id!r} not found in version {payload.boundary_version!r}.",
                404,
            )

    row = db.scalar(
        select(H3CellEligibilityOverride).where(
            H3CellEligibilityOverride.boundary_version == payload.boundary_version,
            H3CellEligibilityOverride.cell == cell,
            H3CellEligibilityOverride.unit_scope == unit_scope,
        )
    )
    if row is None:
        row = H3CellEligibilityOverride(
            id=str(uuid4()),
            boundary_version=payload.boundary_version,
            cell=cell,
            unit_scope=unit_scope,
        )
        db.add(row)
    row.is_eligible = payload.is_eligible
    row.exclusion_reason = payload.exclusion_reason.strip()
    row.note = payload.note.strip()
    row.updated_by = actor_id
    db.flush()

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="h3_eligibility.updated",
            target_type="admin_h3_lookup",
            target_id=f"{payload.boundary_version}:{cell}",
            details={
                "boundary_version": payload.boundary_version,
                "cell": cell,
                "unit_scope": unit_scope,
                "is_eligible": row.is_eligible,
                "exclusion_reason": row.exclusion_reason,
            },
            created_at=_now(),
        )
    )
    return {
        "id": row.id,
        "boundary_version": row.boundary_version,
        "cell": row.cell,
        "unit_scope": row.unit_scope,
        "is_eligible": row.is_eligible,
        "exclusion_reason": row.exclusion_reason,
        "note": row.note,
    }


def compute_spatial_coverage(
    db: Session,
    *,
    boundary_version: str,
    unit_id: str | None = None,
    only_verified: bool = True,
) -> dict[str, Any]:
    """Compute distinct R9 cell spatial coverage over eligible cells without border double counting (M1-54)."""
    now = _now()
    units = db.scalars(
        select(M1AdministrativeUnit)
        .where(M1AdministrativeUnit.version == boundary_version)
        .order_by(M1AdministrativeUnit.code)
    ).all()
    if not units:
        _fail("BOUNDARY_VERSION_NOT_FOUND", f"No administrative units for version {boundary_version!r}.", 404)

    unit_map = {u.id: u for u in units}
    children_map: dict[str | None, list[str]] = defaultdict(list)
    for u in units:
        children_map[u.parent_id].append(u.id)

    lookup_rows = db.scalars(
        select(M1AdminH3Lookup).where(
            M1AdminH3Lookup.boundary_version == boundary_version,
            M1AdminH3Lookup.res == PRIMARY_RES,
        )
    ).all()

    overrides = db.scalars(
        select(H3CellEligibilityOverride).where(
            H3CellEligibilityOverride.boundary_version == boundary_version
        )
    ).all()
    global_override: dict[str, H3CellEligibilityOverride] = {}
    scoped_override: dict[tuple[str, str], H3CellEligibilityOverride] = {}
    for ov in overrides:
        if ov.unit_scope == "*":
            global_override[ov.cell] = ov
        else:
            scoped_override[(ov.cell, ov.unit_scope)] = ov

    raw_cells_by_unit: dict[str, set[str]] = defaultdict(set)
    for lr in lookup_rows:
        raw_cells_by_unit[lr.unit_id].add(lr.cell)

    eligible_cells_by_unit: dict[str, set[str]] = defaultdict(set)
    excluded_cells_by_unit: dict[str, dict[str, str]] = defaultdict(dict)
    for uid, cells in raw_cells_by_unit.items():
        for cell in cells:
            ov = scoped_override.get((cell, uid)) or global_override.get(cell)
            if ov is not None and not ov.is_eligible:
                excluded_cells_by_unit[uid][cell] = ov.exclusion_reason
            else:
                eligible_cells_by_unit[uid].add(cell)

    # Evaluate valid POIs anchored strictly to `boundary_version`
    quality_rows = evaluate_catalog_quality(db, boundary_version=boundary_version, persist=False)
    q_by_id = {q["poi_id"]: q for q in quality_rows}

    snaps = {
        s.poi_id: s
        for s in db.scalars(
            select(POIAdminSnapshot).where(POIAdminSnapshot.boundary_version == boundary_version)
        ).all()
    }
    pois = db.scalars(
        select(POI).where(~POI.verification_status.in_(("hidden", "rejected")))
    ).all()

    covered_cells_by_unit: dict[str, set[str]] = defaultdict(set)
    valid_pois_by_unit: dict[str, int] = defaultdict(int)
    for poi in pois:
        q = q_by_id.get(poi.id)
        is_valid = bool(q and q["counted_as_verified"]) if only_verified else bool(q)
        if not is_valid:
            continue
        snap = snaps.get(poi.id)
        assigned_uid = snap.admin_unit_id if snap else (poi.m1_admin_unit_id if poi.m1_boundary_version == boundary_version else None)
        assign_status = snap.assignment_status if snap else poi.admin_assignment_status
        if not assigned_uid or assign_status != "assigned":
            continue
        cell = poi.h3_r9 or latlng_to_h3(poi.latitude, poi.longitude, PRIMARY_RES)
        # Only count as unit-covered if cell is eligible in that unit (or when no lookup exists yet)
        if not raw_cells_by_unit or cell in eligible_cells_by_unit.get(assigned_uid, ()):
            covered_cells_by_unit[assigned_uid].add(cell)
            valid_pois_by_unit[assigned_uid] += 1

    def _descendants_inclusive(uid: str) -> list[str]:
        collected = [uid]
        stack = [uid]
        while stack:
            cur = stack.pop()
            for ch in children_map.get(cur, ()):
                collected.append(ch)
                stack.append(ch)
        return collected

    target_units = [unit_map[unit_id]] if (unit_id and unit_id in unit_map) else units
    unit_summaries: list[dict[str, Any]] = []
    leaf_eligible_sum = 0
    leaf_covered_sum = 0

    for u in target_units:
        branch_ids = _descendants_inclusive(u.id)
        raw_union = set().union(*(raw_cells_by_unit.get(bid, set()) for bid in branch_ids))
        elig_union = set().union(*(eligible_cells_by_unit.get(bid, set()) for bid in branch_ids))
        cov_union = set().union(*(covered_cells_by_unit.get(bid, set()) for bid in branch_ids))
        excl_map: dict[str, str] = {}
        for bid in branch_ids:
            for c, reason in excluded_cells_by_unit.get(bid, {}).items():
                if c not in elig_union:
                    excl_map[c] = reason
        excl_reasons: dict[str, int] = defaultdict(int)
        for reason in excl_map.values():
            excl_reasons[reason] += 1

        poi_sum = sum(valid_pois_by_unit.get(bid, 0) for bid in branch_ids)
        elig_cnt = len(elig_union)
        cov_cnt = len(cov_union)
        pct = round((cov_cnt / elig_cnt) * 100.0, 2) if elig_cnt > 0 else 0.0
        if u.level == "ward":
            leaf_eligible_sum += elig_cnt
            leaf_covered_sum += cov_cnt

        unit_summaries.append(
            {
                "unit_id": u.id,
                "unit_code": u.code,
                "unit_name": u.name,
                "level": u.level,
                "parent_id": u.parent_id,
                "total_lookup_r9_cells": len(raw_union),
                "excluded_r9_cells": len(excl_map),
                "excluded_by_reason": dict(sorted(excl_reasons.items())),
                "eligible_r9_cells": elig_cnt,
                "covered_r9_cells": cov_cnt,
                "coverage_pct": pct,
                "valid_poi_count": poi_sum,
            }
        )

    # Distinct citywide roll-up over all units in boundary_version
    all_raw = set().union(*raw_cells_by_unit.values()) if raw_cells_by_unit else set()
    all_eligible = set().union(*eligible_cells_by_unit.values()) if eligible_cells_by_unit else set()
    all_covered = set().union(*covered_cells_by_unit.values()) if covered_cells_by_unit else set()
    all_excluded: dict[str, str] = {}
    for uid, emap in excluded_cells_by_unit.items():
        for c, reason in emap.items():
            if c not in all_eligible:
                all_excluded[c] = reason
    all_excl_reasons: dict[str, int] = defaultdict(int)
    for reason in all_excluded.values():
        all_excl_reasons[reason] += 1

    city_eligible = len(all_eligible)
    city_covered = len(all_covered)
    city_pct = round((city_covered / city_eligible) * 100.0, 2) if city_eligible > 0 else 0.0

    return {
        "boundary_version": boundary_version,
        "only_verified": only_verified,
        "as_of": now,
        "denominator_definition": (
            f"Distinct H3 R9 cells intersecting published valid boundaries of {boundary_version}, "
            "minus explicitly excluded non-serviceable cells."
        ),
        "totals": {
            "total_lookup_r9_cells": len(all_raw),
            "excluded_r9_cells": len(all_excluded),
            "excluded_by_reason": dict(sorted(all_excl_reasons.items())),
            "eligible_r9_cells": city_eligible,
            "covered_r9_cells": city_covered,
            "coverage_pct": city_pct,
            "naive_ward_eligible_sum": leaf_eligible_sum,
            "naive_ward_covered_sum": leaf_covered_sum,
            "shared_border_cells_deduped": max(0, leaf_eligible_sum - city_eligible),
        },
        "units": unit_summaries,
        "exclusions": [
            {
                "cell": cell,
                "unit_scope": "*" if cell in global_override else "unit",
                "exclusion_reason": reason,
            }
            for cell, reason in sorted(all_excluded.items())
        ],
    }


# ---------------------------------------------------------------------------
# M1-55: KPI Periods, Anti-Double-Reward Ledger & Adjustment Logs
# ---------------------------------------------------------------------------


def _resolve_poi_actor(db: Session, poi: POI) -> str:
    row = db.scalar(
        select(MapStagingRow).where(MapStagingRow.target_poi_id == poi.id).order_by(MapStagingRow.created_at.desc())
    )
    if row is not None:
        pkg = db.get(MapWorkPackage, row.package_id)
        if pkg is not None and pkg.owner_team:
            return pkg.owner_team
    details = poi.details if isinstance(poi.details, dict) else {}
    if isinstance(details.get("owner_team"), str) and details["owner_team"].strip():
        return details["owner_team"].strip()
    if poi.submitted_by_provider_id:
        return f"provider:{poi.submitted_by_provider_id}"
    if (poi.source_attribution or "").strip():
        return poi.source_attribution.strip()
    return "catalog-ops"


def _in_window(ts: datetime | None, start: datetime, end: datetime) -> bool:
    if ts is None:
        return False
    val = ts.replace(tzinfo=timezone.utc) if ts.tzinfo is None else ts
    s = start.replace(tzinfo=timezone.utc) if start.tzinfo is None else start
    e = end.replace(tzinfo=timezone.utc) if end.tzinfo is None else end
    return s <= val <= e


def create_or_evaluate_kpi_period(
    db: Session,
    payload: KPIPeriodCreateRequest,
    *,
    actor_id: str,
) -> dict[str, Any]:
    """Calculate version-isolated MapOps KPI leaderboard and optionally lock reward claims (M1-55)."""
    if payload.ends_at <= payload.starts_at:
        _fail("INVALID_KPI_WINDOW", "ends_at must be strictly after starts_at.", 422)

    existing_period = db.scalar(
        select(KPIPeriod).where(
            KPIPeriod.period_key == payload.period_key,
            KPIPeriod.boundary_version == payload.boundary_version,
        )
    )
    if existing_period is not None and existing_period.status == "closed":
        _fail(
            "KPI_PERIOD_ALREADY_CLOSED",
            f"KPI period {payload.period_key!r} for {payload.boundary_version!r} is already closed.",
            409,
        )

    period = existing_period
    if period is None:
        period = KPIPeriod(
            id=str(uuid4()),
            period_key=payload.period_key.strip(),
            boundary_version=payload.boundary_version,
            formula_version=KPI_FORMULA_VERSION,
            new_cell_weight=payload.new_cell_weight,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
            status="draft",
            summary={},
        )
        db.add(period)
        db.flush()
    else:
        period.starts_at = payload.starts_at
        period.ends_at = payload.ends_at
        period.new_cell_weight = payload.new_cell_weight
        db.execute(delete(KPILeaderboardEntry).where(KPILeaderboardEntry.period_id == period.id))
        db.flush()

    now = _now()
    quality_rows = evaluate_catalog_quality(db, boundary_version=payload.boundary_version, persist=True)
    q_by_id = {q["poi_id"]: q for q in quality_rows}

    snaps = {
        s.poi_id: s
        for s in db.scalars(
            select(POIAdminSnapshot).where(POIAdminSnapshot.boundary_version == payload.boundary_version)
        ).all()
    }
    pois = db.scalars(
        select(POI).where(~POI.verification_status.in_(("hidden", "rejected"))).order_by(POI.id)
    ).all()

    already_claimed_pois = set(
        db.scalars(select(KPIRewardClaim.entity_key).where(KPIRewardClaim.claim_type == "poi")).all()
    )
    already_claimed_cells = set(
        db.scalars(select(KPIRewardClaim.entity_key).where(KPIRewardClaim.claim_type == "h3_r9")).all()
    )
    excluded_cells = set(
        db.scalars(
            select(H3CellEligibilityOverride.cell).where(
                H3CellEligibilityOverride.boundary_version == payload.boundary_version,
                H3CellEligibilityOverride.is_eligible.is_(False),
            )
        ).all()
    )

    actor_buckets: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "valid_pois": [],
            "new_cells": set(),
            "poi_points": 0.0,
            "cell_points": 0.0,
            "skipped_duplicate_pois": [],
            "skipped_duplicate_cells": [],
            "skipped_unverified_or_outside": [],
        }
    )

    session_claimed_pois = set(already_claimed_pois)
    session_claimed_cells = set(already_claimed_cells)

    for poi in pois:
        q = q_by_id.get(poi.id)
        snap = snaps.get(poi.id)
        assigned_in_ver = (
            (snap is not None and snap.assignment_status == "assigned")
            or (snap is None and poi.m1_boundary_version == payload.boundary_version and poi.admin_assignment_status == "assigned")
        )
        ref_ev = db.scalars(
            select(Evidence)
            .where(
                Evidence.target_type == "poi",
                Evidence.target_id == poi.id,
                Evidence.verification_status == "verified",
            )
            .order_by(Evidence.verified_at.desc())
        ).first()
        activity_ts = (ref_ev.verified_at if ref_ev else None) or poi.updated_at or poi.created_at
        if not _in_window(activity_ts, payload.starts_at, payload.ends_at):
            continue

        actor_key = _resolve_poi_actor(db, poi)
        bucket = actor_buckets[actor_key]

        if not assigned_in_ver or not q or not q["counted_as_verified"]:
            bucket["skipped_unverified_or_outside"].append(
                {
                    "poi_id": poi.id,
                    "reason": "unassigned_in_version" if not assigned_in_ver else "not_verified_or_missing_evidence",
                }
            )
            continue

        if poi.id in session_claimed_pois:
            bucket["skipped_duplicate_pois"].append(poi.id)
            continue

        session_claimed_pois.add(poi.id)
        multiplier = float(q["normalized_score"])
        pts = round(1.0 * multiplier, 4)
        bucket["valid_pois"].append({"poi_id": poi.id, "quality_multiplier": multiplier, "points": pts})
        bucket["poi_points"] = round(float(bucket["poi_points"]) + pts, 4)

        cell = poi.h3_r9 or latlng_to_h3(poi.latitude, poi.longitude, PRIMARY_RES)
        if cell in excluded_cells:
            continue
        if cell in session_claimed_cells:
            bucket["skipped_duplicate_cells"].append(cell)
        else:
            session_claimed_cells.add(cell)
            bucket["new_cells"].add(cell)
            bucket["cell_points"] = round(float(bucket["cell_points"]) + payload.new_cell_weight, 4)

    entries_out: list[dict[str, Any]] = []
    claims_written = 0
    for actor_key, b in sorted(actor_buckets.items()):
        if not b["valid_pois"] and not b["skipped_duplicate_pois"] and not b["skipped_unverified_or_outside"]:
            continue
        total_pts = round(float(b["poi_points"]) + float(b["cell_points"]), 4)
        explanation = {
            "formula": f"valid_poi × quality_multiplier + new_r9_cell × {payload.new_cell_weight}",
            "poi_items": b["valid_pois"],
            "new_cells": sorted(b["new_cells"]),
            "skipped_already_rewarded_pois": b["skipped_duplicate_pois"],
            "skipped_already_rewarded_cells": b["skipped_duplicate_cells"],
            "skipped_unverified_or_outside": b["skipped_unverified_or_outside"],
        }
        entry = KPILeaderboardEntry(
            id=str(uuid4()),
            period_id=period.id,
            actor_key=actor_key,
            valid_poi_count=len(b["valid_pois"]),
            new_covered_cell_count=len(b["new_cells"]),
            poi_points=float(b["poi_points"]),
            cell_points=float(b["cell_points"]),
            manual_adjustment=0.0,
            total_points=total_pts,
            explanation=explanation,
        )
        db.add(entry)
        db.flush()

        if payload.close_period:
            for item in b["valid_pois"]:
                db.add(
                    KPIRewardClaim(
                        id=str(uuid4()),
                        claim_type="poi",
                        entity_key=str(item["poi_id"]),
                        period_id=period.id,
                        boundary_version=payload.boundary_version,
                        actor_key=actor_key,
                        points_awarded=float(item["points"]),
                        created_at=now,
                    )
                )
                claims_written += 1
            for cell_id in sorted(b["new_cells"]):
                db.add(
                    KPIRewardClaim(
                        id=str(uuid4()),
                        claim_type="h3_r9",
                        entity_key=cell_id,
                        period_id=period.id,
                        boundary_version=payload.boundary_version,
                        actor_key=actor_key,
                        points_awarded=payload.new_cell_weight,
                        created_at=now,
                    )
                )
                claims_written += 1

        entries_out.append(_serialize_kpi_entry(entry))

    try:
        db.flush()
    except IntegrityError as exc:
        _fail("KPI_CLAIM_CONFLICT", "Duplicate reward claim blocked by KPI ledger.", 409)
        raise exc

    if payload.close_period:
        period.status = "closed"
        period.closed_by = actor_id
        period.closed_at = now

    period.summary = {
        "entry_count": len(entries_out),
        "total_valid_pois_rewarded": sum(int(e["valid_poi_count"]) for e in entries_out),
        "total_new_cells_rewarded": sum(int(e["new_covered_cell_count"]) for e in entries_out),
        "total_points": round(sum(float(e["total_points"]) for e in entries_out), 4),
        "claims_locked": claims_written if payload.close_period else 0,
    }
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="kpi_period.closed" if payload.close_period else "kpi_period.evaluated",
            target_type="kpi_period",
            target_id=period.id,
            details={"period_key": period.period_key, "boundary_version": period.boundary_version, **period.summary},
            created_at=now,
        )
    )
    entries_out.sort(key=lambda r: (-float(r["total_points"]), r["actor_key"]))
    return {
        **_serialize_kpi_period(period),
        "entries": entries_out,
    }


def _serialize_kpi_period(period: KPIPeriod) -> dict[str, Any]:
    return {
        "id": period.id,
        "period_key": period.period_key,
        "boundary_version": period.boundary_version,
        "formula_version": period.formula_version,
        "new_cell_weight": period.new_cell_weight,
        "starts_at": period.starts_at,
        "ends_at": period.ends_at,
        "status": period.status,
        "closed_at": period.closed_at,
        "summary": period.summary,
        "created_at": period.created_at,
    }


def _serialize_kpi_entry(entry: KPILeaderboardEntry) -> dict[str, Any]:
    return {
        "id": entry.id,
        "period_id": entry.period_id,
        "actor_key": entry.actor_key,
        "valid_poi_count": entry.valid_poi_count,
        "new_covered_cell_count": entry.new_covered_cell_count,
        "poi_points": entry.poi_points,
        "cell_points": entry.cell_points,
        "manual_adjustment": entry.manual_adjustment,
        "total_points": entry.total_points,
        "explanation": entry.explanation,
    }


def list_kpi_periods(db: Session, *, boundary_version: str | None = None) -> list[dict[str, Any]]:
    query = select(KPIPeriod)
    if boundary_version:
        query = query.where(KPIPeriod.boundary_version == boundary_version)
    rows = db.scalars(query.order_by(KPIPeriod.created_at.desc())).all()
    return [_serialize_kpi_period(r) for r in rows]


def get_kpi_period_detail(db: Session, period_id: str) -> dict[str, Any]:
    period = db.get(KPIPeriod, period_id)
    if period is None:
        _fail("KPI_PERIOD_NOT_FOUND", "KPI period not found.", 404)
    entries = db.scalars(
        select(KPILeaderboardEntry)
        .where(KPILeaderboardEntry.period_id == period.id)
        .order_by(KPILeaderboardEntry.total_points.desc(), KPILeaderboardEntry.actor_key)
    ).all()
    adjustments = db.scalars(
        select(KPIAdjustmentLog)
        .where(KPIAdjustmentLog.period_id == period.id)
        .order_by(KPIAdjustmentLog.created_at.desc())
    ).all()
    return {
        **_serialize_kpi_period(period),
        "entries": [_serialize_kpi_entry(e) for e in entries],
        "adjustment_logs": [
            {
                "id": lg.id,
                "entry_id": lg.entry_id,
                "actor_id": lg.actor_id,
                "delta_points": lg.delta_points,
                "previous_total": lg.previous_total,
                "new_total": lg.new_total,
                "reason": lg.reason,
                "created_at": lg.created_at,
            }
            for lg in adjustments
        ],
    }


def adjust_kpi_entry(
    db: Session,
    period_id: str,
    entry_id: str,
    payload: KPIAdjustmentRequest,
    *,
    actor_id: str,
) -> dict[str, Any]:
    period = db.get(KPIPeriod, period_id)
    if period is None:
        _fail("KPI_PERIOD_NOT_FOUND", "KPI period not found.", 404)
    entry = db.scalar(
        select(KPILeaderboardEntry).where(
            KPILeaderboardEntry.id == entry_id,
            KPILeaderboardEntry.period_id == period.id,
        )
    )
    if entry is None:
        _fail("KPI_ENTRY_NOT_FOUND", "KPI leaderboard entry not found.", 404)

    prev_total = float(entry.total_points)
    entry.manual_adjustment = round(float(entry.manual_adjustment) + float(payload.delta_points), 4)
    entry.total_points = round(float(entry.poi_points) + float(entry.cell_points) + float(entry.manual_adjustment), 4)
    now = _now()

    log = KPIAdjustmentLog(
        id=str(uuid4()),
        period_id=period.id,
        entry_id=entry.id,
        actor_id=actor_id,
        delta_points=float(payload.delta_points),
        previous_total=prev_total,
        new_total=float(entry.total_points),
        reason=payload.reason.strip(),
        created_at=now,
    )
    db.add(log)
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="kpi_entry.adjusted",
            target_type="kpi_leaderboard_entry",
            target_id=entry.id,
            details={"period_id": period.id, "delta_points": payload.delta_points, "reason": log.reason},
            created_at=now,
        )
    )
    return {
        "entry": _serialize_kpi_entry(entry),
        "adjustment": {
            "id": log.id,
            "delta_points": log.delta_points,
            "previous_total": prev_total,
            "new_total": entry.total_points,
            "reason": log.reason,
            "created_at": log.created_at,
        },
    }


# ---------------------------------------------------------------------------
# M1-56: Unified Quality/Coverage/Progress Dashboard + CSV Export
# ---------------------------------------------------------------------------


def get_mapops_dashboard(
    db: Session,
    *,
    boundary_version: str,
    unit_id: str | None = None,
    period_id: str | None = None,
) -> dict[str, Any]:
    """Build MapOps dashboard matching published catalog, denominator, missing data & KPI (M1-56)."""
    now = _now()
    coverage = compute_spatial_coverage(db, boundary_version=boundary_version, unit_id=unit_id, only_verified=True)
    quality_rows = evaluate_catalog_quality(db, boundary_version=boundary_version, persist=False)
    q_by_id = {q["poi_id"]: q for q in quality_rows}

    pois = db.scalars(
        select(POI).where(~POI.verification_status.in_(("hidden", "rejected"))).order_by(POI.name)
    ).all()
    snaps = {
        s.poi_id: s
        for s in db.scalars(
            select(POIAdminSnapshot).where(POIAdminSnapshot.boundary_version == boundary_version)
        ).all()
    }

    verified_published_count = sum(1 for p in pois if p.verification_status == "verified")
    verified_eligible_count = sum(1 for q in quality_rows if q["counted_as_verified"])
    pending_count = sum(1 for p in pois if p.verification_status == "pending")
    draft_count = sum(1 for p in pois if p.verification_status == "draft")
    ambiguous_count = sum(
        1
        for p in pois
        if (snaps[p.id].assignment_status if p.id in snaps else p.admin_assignment_status) == "ambiguous"
    )
    outside_count = sum(
        1
        for p in pois
        if (snaps[p.id].assignment_status if p.id in snaps else p.admin_assignment_status) == "outside"
    )
    missing_evidence_count = sum(
        1 for q in quality_rows if "missing_current_verified_evidence" in q["missing_requirements"]
    )
    missing_coords_count = sum(1 for q in quality_rows if "invalid_coordinates" in q["missing_requirements"])
    open_dups = db.scalar(select(func.count(POIDuplicateCandidate.id)).where(POIDuplicateCandidate.status == "open")) or 0

    avg_q = round(sum(float(q["total_score"]) for q in quality_rows) / len(quality_rows), 2) if quality_rows else 0.0

    # Per-cell heatmap over M1AdminH3Lookup(R9) for this boundary_version
    lookup_r9 = db.execute(
        select(M1AdminH3Lookup, M1AdministrativeUnit.code)
        .join(M1AdministrativeUnit, M1AdministrativeUnit.id == M1AdminH3Lookup.unit_id)
        .where(M1AdminH3Lookup.boundary_version == boundary_version, M1AdminH3Lookup.res == PRIMARY_RES)
    ).all()
    overrides = {
        (ov.cell, ov.unit_scope): ov
        for ov in db.scalars(
            select(H3CellEligibilityOverride).where(
                H3CellEligibilityOverride.boundary_version == boundary_version
            )
        ).all()
    }
    cell_units: dict[str, set[str]] = defaultdict(set)
    cell_types: dict[str, str] = {}
    for lr, ucode in lookup_r9:
        if unit_id and lr.unit_id != unit_id:
            continue
        cell_units[lr.cell].add(ucode)
        prev_t = cell_types.get(lr.cell)
        cell_types[lr.cell] = "border" if (prev_t == "border" or lr.intersection_type == "border") else "core"

    pois_in_cell: dict[str, list[POI]] = defaultdict(list)
    for p in pois:
        if unit_id:
            uid = snaps[p.id].admin_unit_id if p.id in snaps else p.m1_admin_unit_id
            if uid != unit_id:
                continue
        c = p.h3_r9 or latlng_to_h3(p.latitude, p.longitude, PRIMARY_RES)
        pois_in_cell[c].append(p)

    all_cells = sorted(set(cell_units.keys()) | set(pois_in_cell.keys()))
    heatmap_cells: list[dict[str, Any]] = []
    for c in all_cells[:1500]:
        c_pois = pois_in_cell.get(c, [])
        c_scores = [float(q_by_id[p.id]["total_score"]) for p in c_pois if p.id in q_by_id]
        verified_cnt = sum(1 for p in c_pois if p.id in q_by_id and q_by_id[p.id]["counted_as_verified"])
        ov = overrides.get((c, unit_id or "*")) or overrides.get((c, "*"))
        is_elig = ov.is_eligible if ov is not None else True
        excl_reason = ov.exclusion_reason if (ov is not None and not ov.is_eligible) else None
        avg_cell_q = round(sum(c_scores) / len(c_scores), 2) if c_scores else 0.0

        if not is_elig:
            heat = "excluded"
        elif verified_cnt > 0 and avg_cell_q >= 70.0:
            heat = "covered_high"
        elif c_pois:
            heat = "covered_low"
        else:
            heat = "uncovered"

        heatmap_cells.append(
            {
                "cell": c,
                "geometry": cell_boundary_geojson(c),
                "intersection_type": cell_types.get(c, "border" if len(cell_units.get(c, ())) > 1 else "core"),
                "unit_codes": sorted(cell_units.get(c, set())),
                "is_eligible": is_elig,
                "exclusion_reason": excl_reason,
                "total_pois": len(c_pois),
                "verified_pois": verified_cnt,
                "avg_quality_score": avg_cell_q,
                "heat_level": heat,
            }
        )

    # Team progress across MapWorkPackage
    pkgs = db.scalars(
        select(MapWorkPackage).where(MapWorkPackage.boundary_version == boundary_version)
    ).all()
    team_stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"owner_team": "", "total_packages": 0, "completed_packages": 0, "disputed_packages": 0, "cells_assigned": 0}
    )
    for pkg in pkgs:
        st = team_stats[pkg.owner_team]
        st["owner_team"] = pkg.owner_team
        st["total_packages"] += 1
        st["cells_assigned"] += len(pkg.cell_ids or [])
        if pkg.status == "completed":
            st["completed_packages"] += 1
        elif pkg.status == "disputed":
            st["disputed_packages"] += 1

    # Active KPI period for this boundary_version
    selected_period = (
        db.get(KPIPeriod, period_id)
        if period_id
        else db.scalars(
            select(KPIPeriod)
            .where(KPIPeriod.boundary_version == boundary_version)
            .order_by(KPIPeriod.created_at.desc())
        ).first()
    )
    kpi_block = (
        get_kpi_period_detail(db, selected_period.id)
        if selected_period and selected_period.boundary_version == boundary_version
        else None
    )

    return {
        "boundary_version": boundary_version,
        "unit_id": unit_id,
        "as_of": now,
        "quality_formula_version": QUALITY_FORMULA_VERSION,
        "catalog_summary": {
            "total_active_pois": len(pois),
            "verified_published_pois": verified_published_count,
            "verified_quality_eligible_pois": verified_eligible_count,
            "pending_pois": pending_count,
            "draft_pois": draft_count,
            "open_duplicate_candidates": int(open_dups),
        },
        "missing_data_summary": {
            "ambiguous_admin_pois": ambiguous_count,
            "outside_admin_pois": outside_count,
            "missing_verified_evidence_pois": missing_evidence_count,
            "invalid_coordinate_pois": missing_coords_count,
        },
        "quality_summary": {
            "average_score": avg_q,
            "verified_eligible_count": verified_eligible_count,
            "incomplete_count": len(quality_rows) - verified_eligible_count,
            "items": sorted(quality_rows, key=lambda x: (float(x["total_score"]), x["poi_name"]))[:100],
        },
        "coverage": coverage,
        "heatmap_cells": heatmap_cells,
        "team_progress": sorted(team_stats.values(), key=lambda x: (-x["completed_packages"], x["owner_team"])),
        "kpi": kpi_block,
    }


def export_mapops_report_csv(
    db: Session,
    *,
    boundary_version: str,
    period_id: str | None = None,
) -> str:
    """Export versioned coverage + quality + missing data report as UTF-8 BOM CSV (M1-56)."""
    dash = get_mapops_dashboard(db, boundary_version=boundary_version, period_id=period_id)
    as_of_iso = dash["as_of"].isoformat() if isinstance(dash["as_of"], datetime) else str(dash["as_of"])
    totals = dash["coverage"]["totals"]

    quality_items = evaluate_catalog_quality(db, boundary_version=boundary_version, persist=False)
    snaps = {
        s.poi_id: s
        for s in db.scalars(
            select(POIAdminSnapshot).where(POIAdminSnapshot.boundary_version == boundary_version)
        ).all()
    }
    pois_by_id = {
        p.id: p
        for p in db.scalars(select(POI).where(~POI.verification_status.in_(("hidden", "rejected")))).all()
    }

    scores_by_unit: dict[str, list[float]] = defaultdict(list)
    missing_ev_by_unit: dict[str, int] = defaultdict(int)
    ambig_by_unit: dict[str, int] = defaultdict(int)
    pub_by_unit: dict[str, int] = defaultdict(int)

    for q in quality_items:
        pid = str(q["poi_id"])
        p = pois_by_id.get(pid)
        if not p:
            continue
        snap = snaps.get(pid)
        uid = snap.admin_unit_id if snap else (p.m1_admin_unit_id if p.m1_boundary_version == boundary_version else None)
        if not uid:
            continue
        scores_by_unit[uid].append(float(q["total_score"]))
        if p.verification_status == "verified":
            pub_by_unit[uid] += 1
        if "missing_current_verified_evidence" in q["missing_requirements"]:
            missing_ev_by_unit[uid] += 1
        if snap and snap.assignment_status == "ambiguous":
            ambig_by_unit[uid] += 1

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "boundary_version",
            "as_of",
            "quality_formula_version",
            "level",
            "unit_code",
            "unit_name",
            "eligible_r9_cells",
            "excluded_r9_cells",
            "covered_r9_cells",
            "coverage_pct",
            "verified_published_pois",
            "verified_quality_eligible_pois",
            "avg_quality_score",
            "missing_evidence_pois",
            "ambiguous_pois",
        ]
    )
    for u in dash["coverage"]["units"]:
        uid = u["unit_id"]
        sc = scores_by_unit.get(uid, [])
        avg_u = round(sum(sc) / len(sc), 2) if sc else 0.0
        writer.writerow(
            [
                boundary_version,
                as_of_iso,
                QUALITY_FORMULA_VERSION,
                u["level"],
                u["unit_code"],
                u["unit_name"],
                u["eligible_r9_cells"],
                u["excluded_r9_cells"],
                u["covered_r9_cells"],
                u["coverage_pct"],
                pub_by_unit.get(uid, 0),
                u["valid_poi_count"],
                avg_u,
                missing_ev_by_unit.get(uid, 0),
                ambig_by_unit.get(uid, 0),
            ]
        )
    writer.writerow(
        [
            boundary_version,
            as_of_iso,
            QUALITY_FORMULA_VERSION,
            "citywide_distinct_rollup",
            "TOTAL",
            "Tổng toàn thành phố (khử trùng ô biên)",
            totals["eligible_r9_cells"],
            totals["excluded_r9_cells"],
            totals["covered_r9_cells"],
            totals["coverage_pct"],
            dash["catalog_summary"]["verified_published_pois"],
            dash["catalog_summary"]["verified_quality_eligible_pois"],
            dash["quality_summary"]["average_score"],
            dash["missing_data_summary"]["missing_verified_evidence_pois"],
            dash["missing_data_summary"]["ambiguous_admin_pois"],
        ]
    )
    return "\ufeff" + buf.getvalue()
