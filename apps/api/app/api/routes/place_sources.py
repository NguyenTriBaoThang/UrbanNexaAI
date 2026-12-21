"""Admin-only source search, staging intake, field evidence and review."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.api.guards import require_user
from app.api.permissions import P
from app.models.entities import PlaceImportCandidate, PlaceSourceEvidence, POI, User
from app.schemas.place_sources import AddSourceEvidence, SourceIntake, SourceRecord, SourceReview, SourceSearch, SourceSubmission
from app.services.evidence_service import is_current_and_unexpired
from app.services.place_source_service import (
    analyze, audit, baseline, candidate_evidence, digest, evidence_view, fail, fetch_osm,
    import_sources, lock_candidate, new_evidence, submit_candidate,
)

router = APIRouter(prefix="/api/admin/place-sources", tags=["M1 source pipeline"])


def write(db: Session, operation):
    try:
        result = operation()
        db.commit()
        return result
    except IntegrityError:
        db.rollback()
        fail("SOURCE_WRITE_CONFLICT", "Nguồn vừa được nhập hoặc hồ sơ vừa thay đổi. Hãy tải lại.")
    except Exception:
        db.rollback()
        raise


def get_candidate(db: Session, candidate_id: str):
    candidate = db.get(PlaceImportCandidate, candidate_id)
    if candidate is None:
        fail("SOURCE_CANDIDATE_NOT_FOUND", "Không tìm thấy hồ sơ nguồn.", 404)
    return candidate


def candidate_view(db: Session, candidate: PlaceImportCandidate, items=None):
    items = candidate_evidence(db, candidate.id) if items is None else items
    target = db.get(POI, candidate.target_poi_id) if candidate.target_poi_id else None
    return {
        "id": candidate.id, "batch_id": candidate.batch_id, "name": candidate.name,
        "external_id": candidate.external_id, "review_status": candidate.review_status,
        "review_version": candidate.review_version, "target_poi_id": candidate.target_poi_id,
        "target_poi_status": target.verification_status if target else None,
        "baseline": baseline(candidate), "analysis": analyze(candidate, items),
    }


@router.post("/search")
def search_sources(payload: SourceSearch, actor: User = Depends(require_user(P.ADMIN_PLACE_IMPORT))):
    return fetch_osm(payload)


@router.post("/import")
def intake_sources(payload: SourceIntake, actor: User = Depends(require_user(P.ADMIN_PLACE_IMPORT)), db: Session = Depends(get_db)):
    return write(db, lambda: import_sources(db, payload, actor.id))


@router.get("/candidates")
def source_queue(
    actor: User = Depends(require_user(P.ADMIN_PLACE_IMPORT)), db: Session = Depends(get_db),
    q: str = Query(default="", max_length=100),
    review_status: str | None = Query(default=None, pattern="^(needs_enrichment|submitted_for_review)$"),
    limit: int = Query(default=25, ge=1, le=100), offset: int = Query(default=0, ge=0),
):
    query = select(PlaceImportCandidate)
    if q.strip():
        query = query.where(PlaceImportCandidate.name.ilike(f"%{q.strip()}%"))
    if review_status:
        query = query.where(PlaceImportCandidate.review_status == review_status)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(PlaceImportCandidate.created_at.desc(), PlaceImportCandidate.id).offset(offset).limit(limit)).all()
    grouped = {item.id: [] for item in rows}
    if grouped:
        for evidence in db.scalars(select(PlaceSourceEvidence).where(PlaceSourceEvidence.candidate_id.in_(grouped))):
            grouped[evidence.candidate_id].append(evidence)
    return {"items": [candidate_view(db, row, grouped[row.id]) for row in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/candidates/{candidate_id}")
def source_detail(candidate_id: str, actor: User = Depends(require_user(P.ADMIN_PLACE_IMPORT)), db: Session = Depends(get_db)):
    candidate = get_candidate(db, candidate_id)
    items = candidate_evidence(db, candidate_id)
    return {**candidate_view(db, candidate, items), "evidence": [evidence_view(item) for item in items]}


@router.post("/candidates/{candidate_id}/evidence", status_code=201)
def add_evidence(candidate_id: str, payload: AddSourceEvidence, actor: User = Depends(require_user(P.ADMIN_PLACE_IMPORT)), db: Session = Depends(get_db)):
    get_candidate(db, candidate_id)

    def operation():
        candidate = lock_candidate(db, candidate_id, payload.expected_version)
        record = SourceRecord(**payload.model_dump(exclude={"expected_version"}), provider="manual", external_id=candidate_id)
        # A reviewer may submit a fresh observation of an unchanged page after expiry.
        sha = digest(record.model_dump(mode="json"))
        existing = db.scalar(select(PlaceSourceEvidence).where(
            PlaceSourceEvidence.provider == "manual", PlaceSourceEvidence.external_id == candidate_id,
            PlaceSourceEvidence.content_sha256 == sha,
        ))
        if existing:
            return {"evidence_id": existing.id, "review_version": candidate.review_version, "already_exists": True}
        item = new_evidence(record, candidate_id, actor.id, sha)
        db.add(item)
        db.flush()
        audit(db, actor.id, "place_source.evidence_added", candidate_id, {"evidence_id": item.id, "fields": sorted(record.field_values)})
        return {"evidence_id": item.id, "review_version": candidate.review_version, "already_exists": False}

    return write(db, operation)


@router.post("/candidates/{candidate_id}/evidence/{evidence_id}/review")
def review_source(candidate_id: str, evidence_id: str, payload: SourceReview, actor: User = Depends(require_user(P.ADMIN_MODERATION)), db: Session = Depends(get_db)):
    get_candidate(db, candidate_id)

    def operation():
        candidate = lock_candidate(db, candidate_id, payload.expected_version)
        item = db.get(PlaceSourceEvidence, evidence_id)
        if item is None or item.candidate_id != candidate_id:
            fail("SOURCE_EVIDENCE_NOT_FOUND", "Bằng chứng không thuộc hồ sơ này.", 404)
        if not payload.note.strip():
            fail("SOURCE_REVIEW_NOTE_REQUIRED", "Ghi lý do cho quyết định duyệt.", 422)
        if payload.action == "approve":
            if not payload.checked_source:
                fail("SOURCE_CONFIRMATION_REQUIRED", "Người duyệt cần mở nguồn và đối chiếu các giá trị được khai báo.", 422)
            if not is_current_and_unexpired(item):
                fail("SOURCE_EVIDENCE_NOT_CURRENT", "Bằng chứng thiếu hạn kiểm tra lại hoặc đã hết hiệu lực.")
            if not item.excerpt.strip() or item.usage_policy == "unknown":
                fail("SOURCE_EVIDENCE_INCOMPLETE", "Cần trích đoạn đối chiếu và xác định phạm vi sử dụng nguồn.")
        previous = item.status
        item.status = "verified" if payload.action == "approve" else "rejected"
        item.reviewed_by = actor.id
        item.reviewed_at = datetime.now(timezone.utc)
        item.review_note = payload.note.strip()
        audit(db, actor.id, "place_source.evidence_reviewed", candidate_id, {"evidence_id": item.id, "previous_status": previous, "status": item.status, "note": item.review_note})
        return {"evidence_id": item.id, "status": item.status, "review_version": candidate.review_version}

    return write(db, operation)


@router.post("/candidates/{candidate_id}/submit")
def submit_source(candidate_id: str, payload: SourceSubmission, actor: User = Depends(require_user(P.ADMIN_PLACE_IMPORT)), db: Session = Depends(get_db)):
    candidate = get_candidate(db, candidate_id)
    if candidate.target_poi_id:
        return {"poi_id": candidate.target_poi_id, "status": "already_submitted", "review_version": candidate.review_version}
    return write(db, lambda: submit_candidate(db, lock_candidate(db, candidate_id, payload.expected_version), payload.selected_evidence, actor.id))
