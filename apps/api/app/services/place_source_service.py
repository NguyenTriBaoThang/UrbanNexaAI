"""M1 source discovery and review. Importing never publishes or verifies data."""

import hashlib
import json
import re
import time
import unicodedata
from datetime import datetime, timezone
from uuid import uuid4

import httpx
from fastapi import HTTPException
from geoalchemy2.elements import WKTElement
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.entities import AuditLog, Evidence, PlaceImportBatch, PlaceImportCandidate, PlaceSourceEvidence, POI
from app.schemas.place_sources import SOURCE_FIELDS, SourceIntake, SourceRecord, SourceSearch, public_https_url
from app.services.evidence_service import REQUIRED_FIELDS, is_current_and_unexpired

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
MAX_RESPONSE_BYTES = 2_000_000
_search_cache: dict[str, tuple[float, dict]] = {}


def fail(code: str, message: str, status: int = 409, **details):
    raise HTTPException(status, detail={"code": code, "message": message, **details})


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def audit(db: Session, actor_id: str, action: str, target_id: str, details: dict):
    db.add(AuditLog(actor_id=actor_id, action=action, target_type="place_source", target_id=target_id, details=details))


def fetch_osm(payload: SourceSearch) -> dict:
    """Fixed provider endpoint only: citation URLs are never fetched by this service."""
    key = digest(payload.model_dump())
    cached = _search_cache.get(key)
    if cached and cached[0] > time.monotonic():
        return cached[1]
    # Escape regex metacharacters separately from Overpass string quoting.
    literal = re.sub(r"([.\[\]{}()^$*+?|\\])", r"\\\1", payload.query.strip())
    name = json.dumps(literal, ensure_ascii=False)
    bbox = f"{payload.south},{payload.west},{payload.north},{payload.east}"
    query = f'[out:json][timeout:15][maxsize:8388608];nwr["name"~{name},i]({bbox});out meta center {payload.limit};'
    try:
        with httpx.Client(timeout=20, follow_redirects=False, trust_env=False) as client:
            with client.stream("POST", OVERPASS_URL, data={"data": query}, headers={"User-Agent": "UrbanNexaAI-M1/1.0", "Accept": "application/json"}) as response:
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_RESPONSE_BYTES:
                        fail("SOURCE_RESPONSE_TOO_LARGE", "Nguồn trả quá nhiều dữ liệu. Hãy thu nhỏ vùng tìm kiếm.", 502)
        document = json.loads(body)
        if not isinstance(document, dict) or not isinstance(document.get("elements"), list) or document.get("remark"):
            raise ValueError("Incomplete provider result")
    except (httpx.HTTPError, ValueError, TypeError):
        fail("SOURCE_PROVIDER_UNAVAILABLE", "Chưa tìm được nguồn OSM lúc này. Hãy thử lại hoặc nhập file nguồn.", 502)
    now = datetime.now(timezone.utc)
    results = []
    for element in document["elements"][:payload.limit]:
        if not isinstance(element, dict) or element.get("type") not in {"node", "way", "relation"} or not isinstance(element.get("id"), int):
            continue
        tags = element.get("tags")
        if not isinstance(tags, dict) or not isinstance(tags.get("name"), str) or not tags["name"].strip():
            continue
        values = {"name": tags["name"][:180]}
        category = tags.get("tourism") or tags.get("amenity") or tags.get("shop") or tags.get("historic")
        if isinstance(category, str) and category.strip():
            values["category"] = category[:40]
        location = element if element.get("type") == "node" else element.get("center", {})
        if isinstance(location, dict):
            for source_field, field in (("lat", "latitude"), ("lon", "longitude")):
                if isinstance(location.get(source_field), (int, float)):
                    values[field] = location[source_field]
        address = tags.get("addr:full") or ", ".join(str(tags[item]) for item in ("addr:housenumber", "addr:street", "addr:suburb", "addr:city") if tags.get(item))
        if address:
            values["address"] = str(address)[:300]
        if tags.get("opening_hours"):
            values["opening_hours"] = str(tags["opening_hours"])[:200]
        identity = f'{element["type"]}/{element["id"]}'
        # Preserve tags/coordinates and the map edit timestamp, without mapper personal data.
        snapshot = {"type": element["type"], "id": element["id"], "version": element.get("version"), "timestamp": element.get("timestamp"), "tags": tags, "location": location if element["type"] != "node" else {"lat": element.get("lat"), "lon": element.get("lon")}}
        try:
            record = SourceRecord(
                provider="osm", external_id=identity,
                source_uri=f"https://www.openstreetmap.org/{identity}", source_type="osm",
                source_label="© OpenStreetMap contributors", license="ODbL-1.0", usage_policy="redistributable",
                field_values=values, excerpt=json.dumps(values, ensure_ascii=False), raw_snapshot=snapshot, observed_at=now,
            )
        except ValueError:
            continue
        related_sources = []
        for tag in ("website", "contact:website"):
            if isinstance(tags.get(tag), str):
                try:
                    related_sources.append({"label": "Website do OSM khai báo — cần đối chiếu", "url": public_https_url(tags[tag])})
                except ValueError:
                    pass
        wikidata = tags.get("wikidata")
        if isinstance(wikidata, str) and re.fullmatch(r"Q\d+", wikidata):
            related_sources.append({"label": "Wikidata — nguồn tham khảo", "url": f"https://www.wikidata.org/wiki/{wikidata}"})
        results.append({"record": record.model_dump(mode="json"), "related_sources": related_sources})
    result = {"provider": "osm", "results": results, "as_of": now.isoformat(), "attribution": "© OpenStreetMap contributors, ODbL-1.0", "notice": "Kết quả là đề xuất chưa xác minh; tâm way/relation chưa chắc là cổng vào. Khung tìm kiếm không phải ranh phường."}
    if len(_search_cache) >= 128:
        _search_cache.pop(next(iter(_search_cache)))
    _search_cache[key] = (time.monotonic() + 300, result)
    return result


def snapshot_hash(record: SourceRecord) -> str:
    # Repeat retrieval must not duplicate data or silently extend an evidence expiry.
    content = record.model_dump(mode="json", exclude={"observed_at", "expires_at", "raw_snapshot"})
    return digest(content)


def new_evidence(record: SourceRecord, candidate_id: str, actor_id: str, sha: str) -> PlaceSourceEvidence:
    return PlaceSourceEvidence(
        candidate_id=candidate_id, provider=record.provider, external_id=record.external_id,
        content_sha256=sha, source_uri=record.source_uri, source_type=record.source_type,
        source_label=record.source_label, license=record.license, usage_policy=record.usage_policy,
        field_values=record.field_values, excerpt=record.excerpt, raw_snapshot=record.raw_snapshot,
        observed_at=record.observed_at, expires_at=record.expires_at, submitted_by=actor_id, status="pending",
    )


def import_sources(db: Session, payload: SourceIntake, actor_id: str) -> dict:
    identities = [(record.provider, record.external_id) for record in payload.records]
    if len(identities) != len(set(identities)):
        fail("DUPLICATE_SOURCE_ID", "Một lần nhập chỉ nhận một bản ghi cho mỗi mã nguồn.", 422)
    for record in payload.records:
        if "name" not in record.field_values:
            fail("SOURCE_NAME_REQUIRED", "Bản ghi nhập mới cần có tên địa điểm.", 422)
    hashes = [(record, snapshot_hash(record)) for record in payload.records]
    batch_hash = digest(sorted((record.provider, record.external_id, sha) for record, sha in hashes))
    existing_batch = db.scalar(select(PlaceImportBatch).where(PlaceImportBatch.source_sha256 == batch_hash))
    existing = {}
    previous_targets = {}
    for record, sha in hashes:
        snapshots = db.scalars(select(PlaceSourceEvidence).where(
            PlaceSourceEvidence.provider == record.provider, PlaceSourceEvidence.external_id == record.external_id,
        ).order_by(PlaceSourceEvidence.created_at.desc())).all()
        if snapshots:
            old_candidate = db.get(PlaceImportCandidate, snapshots[0].candidate_id)
            if old_candidate and old_candidate.target_poi_id:
                previous_targets[(record.provider, record.external_id)] = old_candidate.target_poi_id
        for snapshot in snapshots:
            if snapshot.content_sha256 == sha:
                existing[(record.provider, record.external_id)] = snapshot
                break
    fresh = [(record, sha) for record, sha in hashes if (record.provider, record.external_id) not in existing]
    result = {"batch_id": existing_batch.id if existing_batch else None, "record_count": len(payload.records), "imported_count": len(fresh), "skipped_count": len(existing), "already_imported": not fresh, "dry_run": payload.dry_run}
    if payload.dry_run:
        result["missing_by_record"] = [{"external_id": record.external_id, "missing_fields": sorted(REQUIRED_FIELDS["poi"] - record.field_values.keys())} for record, _ in hashes]
        return result
    if not fresh:
        if not result["batch_id"] and existing:
            result["batch_id"] = db.get(PlaceImportCandidate, next(iter(existing.values())).candidate_id).batch_id
        return result
    batch = PlaceImportBatch(id=str(uuid4()), source_name=payload.source_name.strip(), source_sha256=batch_hash, worksheet_name="M1_sources", imported_by=actor_id, record_count=len(fresh), quality_summary={"records": len(fresh), "skipped": len(existing), "all_records_status": "needs_enrichment"})
    db.add(batch)
    for index, (record, sha) in enumerate(fresh, 1):
        values = record.field_values
        missing = sorted(REQUIRED_FIELDS["poi"] - values.keys())
        flags = [f"missing_{field}" for field in missing] + ["field_level_evidence_pending"]
        if not record.expires_at:
            flags.append("expires_at_missing")
        if record.usage_policy == "unknown":
            flags.append("source_usage_unknown")
        previous_target = previous_targets.get((record.provider, record.external_id))
        if previous_target:
            flags.append("existing_poi_update_requires_draft")
        candidate = PlaceImportCandidate(
            id=str(uuid4()), batch_id=batch.id,
            external_id=f"{record.provider}:{record.external_id}" if len(f"{record.provider}:{record.external_id}") <= 128 else f"{record.provider}:{digest(record.external_id)}",
            source_row=index,
            name=str(values["name"]), kind=str(values.get("category") or "unknown"),
            raw_payload={**values, "lat": values.get("latitude"), "lon": values.get("longitude"), "source_url": record.source_uri, "source_provider": record.provider, "source_external_id": record.external_id, "source_snapshot_sha256": sha, "license": record.license, "related_poi_id": previous_target},
            quality_flags=flags, review_status="needs_enrichment",
        )
        db.add(candidate)
        db.add(new_evidence(record, candidate.id, actor_id, sha))
    audit(db, actor_id, "place_source.imported", batch.id, {"records": len(fresh), "skipped": len(existing)})
    db.flush()
    result["batch_id"] = batch.id
    return result


def candidate_evidence(db: Session, candidate_id: str) -> list[PlaceSourceEvidence]:
    return list(db.scalars(select(PlaceSourceEvidence).where(PlaceSourceEvidence.candidate_id == candidate_id).order_by(PlaceSourceEvidence.created_at, PlaceSourceEvidence.id)))


def baseline(candidate: PlaceImportCandidate) -> dict:
    raw = candidate.raw_payload or {}
    return {"name": candidate.name, "category": candidate.kind, "address": raw.get("address") or raw.get("full_address"),
            "latitude": raw.get("latitude", raw.get("lat")), "longitude": raw.get("longitude", raw.get("lon")),
            "opening_hours": raw.get("opening_hours") or raw.get("open_hours"), "ticket_info": raw.get("ticket_info"), "description": raw.get("description")}


def normalized(field: str, value):
    if field in {"latitude", "longitude"}:
        try:
            return round(float(value), 5)
        except (ValueError, TypeError):
            return str(value)
    return " ".join(unicodedata.normalize("NFKC", str(value)).casefold().split())


def evidence_view(item: PlaceSourceEvidence) -> dict:
    return {field: getattr(item, field) for field in (
        "id", "provider", "external_id", "source_uri", "source_type", "source_label", "license", "usage_policy", "content_sha256",
        "field_values", "excerpt", "raw_snapshot", "observed_at", "expires_at", "status", "reviewed_by", "reviewed_at", "review_note", "created_at",
    )} | {"current": is_current_and_unexpired(item)}


def analyze(candidate: PlaceImportCandidate, items: list[PlaceSourceEvidence]) -> dict:
    values = baseline(candidate)
    active = [item for item in items if item.status != "rejected" and is_current_and_unexpired(item)]
    approved = [item for item in active if item.status == "verified"]
    coverage = {field for item in approved for field in item.field_values}
    conflicts = []
    baseline_disagreements = []
    for field in SOURCE_FIELDS:
        claims = [{"evidence_id": item.id, "value": item.field_values[field], "status": item.status, "source_label": item.source_label} for item in active if field in item.field_values]
        variants = {normalized(field, claim["value"]) for claim in claims}
        if len(variants) > 1:
            conflicts.append({"field": field, "claims": claims})
        if values.get(field) not in (None, "", "unknown") and any(normalized(field, claim["value"]) != normalized(field, values[field]) for claim in claims):
            baseline_disagreements.append({"field": field, "baseline": values[field], "claims": claims})
    return {
        "missing_fields": sorted(field for field in REQUIRED_FIELDS["poi"] if values.get(field) in (None, "", "unknown")),
        "unverified_fields": sorted(REQUIRED_FIELDS["poi"] - coverage),
        "conflicts": conflicts, "baseline_disagreements": baseline_disagreements,
        "undated_or_expired_count": sum(item.status != "rejected" and not is_current_and_unexpired(item) for item in items),
        "pending_count": sum(item.status == "pending" for item in items),
        "approved_count": len(approved),
        "existing_poi_update_requires_draft": bool((candidate.raw_payload or {}).get("related_poi_id")),
    }


def lock_candidate(db: Session, candidate_id: str, expected_version: int) -> PlaceImportCandidate:
    # Compare-and-swap works on PostgreSQL and SQLite; row locks alone cannot detect stale forms.
    result = db.execute(update(PlaceImportCandidate).where(
        PlaceImportCandidate.id == candidate_id, PlaceImportCandidate.review_version == expected_version,
    ).values(review_version=PlaceImportCandidate.review_version + 1).execution_options(synchronize_session=False))
    if result.rowcount != 1:
        fail("SOURCE_REVIEW_CHANGED", "Hồ sơ vừa thay đổi. Hãy tải lại trước khi tiếp tục.")
    candidate = db.get(PlaceImportCandidate, candidate_id, populate_existing=True)
    if candidate.target_poi_id:
        fail("SOURCE_ALREADY_SUBMITTED", "Hồ sơ đã gửi sang danh mục; bằng chứng nguồn được giữ nguyên.")
    return candidate


def submit_candidate(db: Session, candidate: PlaceImportCandidate, selected: dict[str, str], actor_id: str) -> dict:
    if (candidate.raw_payload or {}).get("related_poi_id"):
        fail("SOURCE_EXISTING_POI_UPDATE", "Nguồn thay đổi liên quan POI đã có. Cần xử lý qua bản nháp; không tạo POI trùng hoặc ghi đè dữ liệu công bố.")
    if set(selected) - SOURCE_FIELDS.keys():
        fail("SOURCE_SELECTION_INVALID", "Có trường chọn nguồn không được hỗ trợ.", 422)
    all_items = candidate_evidence(db, candidate.id)
    approved = {item.id: item for item in all_items if item.status == "verified" and is_current_and_unexpired(item)}
    values = {}
    chosen = {}
    missing = []
    unresolved = []
    for field in SOURCE_FIELDS:
        options = [item for item in approved.values() if field in item.field_values]
        evidence_id = selected.get(field)
        if evidence_id:
            item = approved.get(evidence_id)
            if item is None or field not in item.field_values:
                fail("SOURCE_SELECTION_INVALID", "Nguồn được chọn chưa duyệt, hết hạn hoặc không xác nhận trường này.", 422, field=field)
        elif not options:
            if field in REQUIRED_FIELDS["poi"]:
                missing.append(field)
            continue
        elif len({normalized(field, item.field_values[field]) for item in options}) > 1:
            unresolved.append(field)
            continue
        else:
            item = options[0]
        values[field] = item.field_values[field]
        chosen[field] = item
    # Pending contradictory evidence must be reviewed or explicitly resolved, not silently ignored.
    for conflict in analyze(candidate, all_items)["conflicts"]:
        if conflict["field"] not in selected:
            unresolved.append(conflict["field"])
    if missing or unresolved:
        fail("SOURCE_REVIEW_INCOMPLETE", "Cần đủ bằng chứng đã duyệt và chọn nguồn cho các trường mâu thuẫn.", missing_fields=missing, conflicting_fields=sorted(set(unresolved)))
    poi = POI(
        id=str(uuid4()), name=values["name"], category=values["category"], address=values["address"],
        latitude=values["latitude"], longitude=values["longitude"], geom=WKTElement(f'POINT({values["longitude"]} {values["latitude"]})', srid=4326),
        description=values.get("description", ""), opening_hours=values.get("opening_hours"), ticket_info=values.get("ticket_info"),
        verification_status="pending", source_attribution="; ".join(sorted({item.source_label for item in chosen.values()})),
        source_url=chosen["name"].source_uri, details={"source_candidate_id": candidate.id, "selected_evidence": {field: item.id for field, item in chosen.items()}},
    )
    db.add(poi)
    for evidence_id in {item.id for item in chosen.values()}:
        source = approved[evidence_id]
        # The legacy publication gate expects the five core fields. Optional claims remain in the source ledger.
        fields = sorted(field for field, item in chosen.items() if item.id == evidence_id and field in REQUIRED_FIELDS["poi"])
        if fields:
            db.add(Evidence(
                source_uri=source.source_uri, source_type=source.source_type, source_label=source.source_label, license=source.license,
                target_type="poi", target_id=poi.id, target_revision=1, fields_covered=fields,
                observed_at=source.observed_at, valid_from=source.observed_at, expires_at=source.expires_at,
                verification_status="verified", submitted_by=source.submitted_by, verified_by=source.reviewed_by,
                verified_at=source.reviewed_at, reviewed_by=source.reviewed_by, reviewed_at=source.reviewed_at,
                notes=f"M1 source evidence {source.id}; snapshot {source.content_sha256}; {source.review_note}",
            ))
    candidate.target_poi_id = poi.id
    candidate.review_status = "submitted_for_review"
    audit(db, actor_id, "place_source.submitted", candidate.id, {"poi_id": poi.id, "selected_evidence": {field: item.id for field, item in chosen.items()}})
    db.flush()
    return {"poi_id": poi.id, "status": "pending_review", "review_version": candidate.review_version}
