"""M3-09..M3-15: Unified M1 catalog, H3 geospatial, VN lexical + typo, E5/RRF hybrid retrieval & evidence cards."""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.db.spatial import geodesic_distance_meters
from app.models.entities import Evidence, Experience, POI, PlaceReview
from app.models.insight_entities import PlaceInsight
from app.models.trip_entities import TripPlace
from app.schemas.m3_chat import M3RetrievalSearchRequest, M3RetrievalSearchResponse, POIEvidenceCard
from app.services.catalog_h3_geometry import cells_covering_radius, lat_lon_to_cell
from app.services.catalog_hours import evaluate_poi_hours, has_known_hours
from app.services.e5_search_service import E5NotConfigured, E5ProviderError, E5SearchService
from app.services.evidence_service import is_current_and_unexpired
from app.services.m3.intents import fold_vn
from app.services.m5.taste import diet_note, is_outdoor_place, taste_fits, taste_reasons
from app.services.place_facts import PlacePrice, hours_expired, place_price, place_trust, slot_cost_basis
from app.services.place_insights import bookable_statuses, schedulable

logger = logging.getLogger("urbannexa.m3.retrieval")

_STOPWORDS = {
    "quan", "diem", "dia", "cho", "mot", "nhung", "cac", "giup", "minh", "toi", "ban",
    "gan", "o", "tai", "trong", "cua", "va", "hay", "hoac", "tim", "goi", "y", "nao", "co",
    "near", "the", "and", "for", "with", "best", "good", "find",
}


@dataclass(frozen=True)
class RetrievalWeights:
    intent_match: float = 0.45
    distance: float = 0.25
    freshness: float = 0.15
    rating: float = 0.15
    taste: float = 0.45  # added only when the visitor told us their taste


DEFAULT_RETRIEVAL_WEIGHTS = RetrievalWeights()


def _tokenize_vn(text: str) -> list[str]:
    folded = fold_vn(text)
    raw = re.findall(r"[a-z0-9]{2,}", folded)
    return [tok for tok in raw if tok not in _STOPWORDS]


def _levenshtein_bounded(a: str, b: str, max_dist: int = 2) -> int:
    if abs(len(a) - len(b)) > max_dist:
        return max_dist + 1
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        row_min = i
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            val = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
            curr.append(val)
            if val < row_min:
                row_min = val
        if row_min > max_dist:
            return max_dist + 1
        prev = curr
    return prev[-1]


def _char_ngrams(text: str, n: int = 3) -> Counter[str]:
    cleaned = f" {fold_vn(text)} "
    return Counter(cleaned[i : i + n] for i in range(max(0, len(cleaned) - n + 1)))


def _cosine_counter(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a) & set(b)
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def lexical_score_poi(query: str, poi: POI) -> tuple[float, list[str]]:
    """M3-11: Unicode-folded Vietnamese lexical + alias + bounded typo-tolerant score."""
    q_fold = fold_vn(query).strip()
    if not q_fold:
        return 0.0, []
    q_tokens = _tokenize_vn(query)
    if not q_tokens:
        q_tokens = re.findall(r"[a-z0-9]+", q_fold)

    name_fold = fold_vn(poi.name)
    aliases_fold = [fold_vn(a) for a in (poi.aliases or [])]
    extra_fold = fold_vn(" ".join([poi.category, poi.district or "", poi.ward_code or "", poi.address or "", *(poi.tags or []), poi.description or ""]))
    doc_tokens = set(_tokenize_vn(f"{poi.name} {' '.join(poi.aliases or [])} {poi.category} {poi.district or ''} {poi.address or ''} {' '.join(poi.tags or [])} {poi.description or ''}"))

    reasons: list[str] = []
    score = 0.0

    # Exact phrase / alias match
    if q_fold in name_fold or name_fold in q_fold:
        score += 1.0
        reasons.append("EXACT_NAME_MATCH")
    elif any(al and (q_fold in al or al in q_fold) for al in aliases_fold):
        score += 0.92
        reasons.append("ALIAS_MATCH")

    # Token + bounded typo match (edit distance <= 1 for len 4-6, <= 2 for len >= 7)
    if q_tokens:
        hits = 0.0
        typo_used = False
        for qt in q_tokens:
            if qt in doc_tokens or qt in name_fold or qt in extra_fold:
                hits += 1.0
            elif len(qt) >= 4:
                max_d = 1 if len(qt) <= 6 else 2
                best_d = min((_levenshtein_bounded(qt, dt, max_d) for dt in doc_tokens), default=max_d + 1)
                if best_d <= max_d:
                    hits += 0.72 if best_d == 1 else 0.55
                    typo_used = True
        token_ratio = hits / len(q_tokens)
        score = max(score, token_ratio * 0.9)
        if hits > 0:
            reasons.append("TYPO_TOLERANT_MATCH" if typo_used else "LEXICAL_TOKEN_MATCH")

    return min(1.0, round(score, 4)), reasons


def semantic_scores_for_pois(query: str, pois: list[POI]) -> tuple[list[float], str]:
    """M3-12: Local E5 embedding score when E5_MODEL_PATH is installed, else deterministic char-trigram cosine."""
    passages = [
        f"{p.name} | {', '.join(p.aliases or [])} | {p.category} | {p.district or ''} {p.address or ''} | {' '.join(p.tags or [])} | {p.description or ''}"
        for p in pois
    ]
    if not passages:
        return [], "empty"
    try:
        scores = E5SearchService().embed_and_rank(query, passages)
        norm = [max(0.0, min(1.0, (float(s) + 1.0) / 2.0)) for s in scores]
        return norm, "intfloat/multilingual-e5-base"
    except E5NotConfigured:
        logger.debug("E5 model not configured; using deterministic tfidf-char3-fallback-v1")
    except E5ProviderError:
        logger.error("Local E5 inference failed; falling back to tfidf-char3-fallback-v1", exc_info=True)
    q_ng = _char_ngrams(query, 3)
    q_w = Counter(_tokenize_vn(query))
    fallback: list[float] = []
    for passage in passages:
        c3 = _cosine_counter(q_ng, _char_ngrams(passage, 3))
        cw = _cosine_counter(q_w, Counter(_tokenize_vn(passage)))
        fallback.append(round(0.65 * c3 + 0.35 * cw, 4))
    return fallback, "tfidf-char3-fallback-v1"


def reciprocal_rank_fusion(
    lex_scores: list[float],
    sem_scores: list[float],
    *,
    k: int = 60,
) -> list[float]:
    """Reciprocal Rank Fusion (RRF) over lexical and semantic rank lists."""
    n = len(lex_scores)
    if n == 0:
        return []
    lex_order = sorted(range(n), key=lambda i: -lex_scores[i])
    sem_order = sorted(range(n), key=lambda i: -sem_scores[i])
    lex_rank = {idx: rank + 1 for rank, idx in enumerate(lex_order)}
    sem_rank = {idx: rank + 1 for rank, idx in enumerate(sem_order)}
    raw = [1.0 / (k + lex_rank[i]) + 1.0 / (k + sem_rank[i]) for i in range(n)]
    max_v = max(raw) or 1.0
    return [round(v / max_v, 4) for v in raw]


def _build_legacy_trip_place_bridge(db: Session, pois: list[POI]) -> dict[str, int]:
    """M3-09: Map canonical M1 POI.id -> legacy TripPlace.id safely using a savepoint."""
    try:
        with db.begin_nested():
            legacy_rows = db.scalars(select(TripPlace)).all()
    except SQLAlchemyError:
        logger.warning("Legacy TripPlace bridge query skipped due to DB error", exc_info=True)
        return {}
    if not legacy_rows:
        return {}
    by_ext = {row.ext_id: row.id for row in legacy_rows if row.ext_id}
    by_name = {fold_vn(row.name): row.id for row in legacy_rows}
    mapping: dict[str, int] = {}
    for poi in pois:
        if poi.stable_key and poi.stable_key in by_ext:
            mapping[poi.id] = by_ext[poi.stable_key]
        elif poi.id in by_ext:
            mapping[poi.id] = by_ext[poi.id]
        else:
            folded = fold_vn(poi.name)
            if folded in by_name:
                mapping[poi.id] = by_name[folded]
    return mapping


def search_unified_pois(
    db: Session,
    req: M3RetrievalSearchRequest,
    *,
    weights: RetrievalWeights = DEFAULT_RETRIEVAL_WEIGHTS,
    now: datetime | None = None,
) -> M3RetrievalSearchResponse:
    """M3-09..M3-15: Unified M1 catalog search with H3, lexical+typo, E5/RRF, context filters & evidence."""
    check_now = now or datetime.now(timezone.utc)
    must_set = set(req.must_visit_poi_ids)
    taste = req.taste if req.taste and req.taste.is_set() else None

    # M3-09: Only query published canonical POIs the chat may offer!
    pois = db.scalars(
        select(POI)
        .where(schedulable())
        .options(
            selectinload(POI.entrances),
            selectinload(POI.experiences).selectinload(Experience.slots),
        )
    ).unique().all()

    if not pois:
        return M3RetrievalSearchResponse(mode=req.mode, semantic_backend="none", total_candidates=0, items=[])

    # Load verified evidence & community ratings in bulk
    poi_ids = [p.id for p in pois]
    ev_rows = db.scalars(select(Evidence).where(Evidence.target_type == "poi", Evidence.target_id.in_(poi_ids))).all()
    evidence_by_poi: dict[str, list[Evidence]] = {}
    for ev in ev_rows:
        evidence_by_poi.setdefault(ev.target_id, []).append(ev)

    insights = {
        row.poi_id: row for row in db.scalars(select(PlaceInsight).where(PlaceInsight.active.is_(True)))
        if isinstance(row.labels, dict)
    }

    rating_rows = db.scalars(
        select(PlaceReview).where(PlaceReview.poi_id.in_(poi_ids), PlaceReview.status == "published")
    ).all()
    ratings_by_poi: dict[str, list[float]] = {}
    for rev in rating_rows:
        ratings_by_poi.setdefault(rev.poi_id, []).append(float(rev.rating))

    legacy_map = _build_legacy_trip_place_bridge(db, pois)

    # M3-10: Geospatial filter via H3 + radius while ALWAYS retaining `must_visit_poi_ids` outside region!
    h3_cells: set[str] = set()
    if req.latitude is not None and req.longitude is not None:
        h3_cells = set(cells_covering_radius(req.latitude, req.longitude, req.radius_m, 9))

    # Detect duplicate names to populate branch disambiguation labels (M3-11)
    name_counts = Counter(fold_vn(p.name) for p in pois)

    query_fold = fold_vn(req.query)
    filtered: list[tuple[POI, int | None, list[str], str, str | None, PlacePrice, float, list[str]]] = []
    for poi in pois:
        is_must = poi.id in must_set
        if req.category and not is_must:
            cat_q = fold_vn(req.category)
            poi_cats = {fold_vn(poi.category), *(fold_vn(t) for t in (poi.tags or []))}
            if cat_q not in poi_cats:
                continue

        dist_m: int | None = None
        if req.latitude is not None and req.longitude is not None:
            dist_m = int(round(geodesic_distance_meters(req.latitude, req.longitude, poi.latitude, poi.longitude)))
            poi_h3 = poi.h3_r9 or lat_lon_to_cell(poi.latitude, poi.longitude, 9)
            if not is_must and poi_h3 not in h3_cells and dist_m > req.radius_m:
                continue

        # M3-13 Context filtering + explicit unknown flags (NEVER turn unknown into guaranteed feasible)
        unknown_flags: list[str] = []
        lapsed = hours_expired(poi, evidence_by_poi.get(poi.id) or [], check_now)
        structured_hours, opening_hours = (None, None) if lapsed else (poi.structured_hours, poi.opening_hours)
        hours_known = has_known_hours(structured_hours, opening_hours)
        if req.open_at is not None:
            h_eval = evaluate_poi_hours(structured_hours, opening_hours, req.open_at)
            open_state = h_eval.state
            if open_state == "closed" and not is_must:
                continue
            if open_state == "unknown":
                unknown_flags.append("HOURS_UNKNOWN")
        else:
            open_state = "known" if hours_known else "unknown"
            if not hours_known:
                unknown_flags.append("HOURS_UNKNOWN")

        exps = list(poi.experiences or [])
        if req.indoor_only and not is_must:
            if exps and not any(e.is_indoor for e in exps):
                continue
            if not exps and is_outdoor_place(poi.category):
                continue

        offered = [e for e in exps if e.verification_status in bookable_statuses()]
        insight = insights.get(poi.id)
        tags = [tag for e in offered for tag in e.intent_tags or []]
        fit = 0.0
        if taste is not None:
            asked_for = is_must or fold_vn(poi.name) in query_fold
            quality = float(poi.quality_score) if poi.quality_score is not None else (0.85 if poi.verification_status == "verified" else 0.65)
            fit = max(taste_fits(poi, insight, taste, quality, extra_tags=tags).values())
            if taste.likes and not fit and not asked_for:
                continue
            # The planner's rule: a place to eat needs a visitor who found vegetarian food there.
            if diet_note(poi, insight, taste) and "an:chay" not in (insight.labels if insight else {}) and not asked_for:
                continue

        prices = [int(e.price_vnd) for e in offered if e.price_vnd is not None]
        price = (
            PlacePrice(slot_cost_basis(min(prices)), min(prices)) if prices
            else place_price(poi, insight, evidence_by_poi.get(poi.id) or [], check_now)
        )
        if price.basis == "unknown":
            unknown_flags.append("PRICE_UNKNOWN")

        if req.max_budget_vnd is not None and not is_must:
            if (price.per_person_vnd or 0) * (req.party_size or 1) > req.max_budget_vnd:
                continue
            if req.max_budget_vnd == 0 and price.basis != "free":
                continue

        filtered.append((poi, dist_m, unknown_flags, open_state, opening_hours, price, fit, tags))

    if not filtered:
        return M3RetrievalSearchResponse(mode=req.mode, semantic_backend="none", total_candidates=0, items=[])

    cand_pois = [row[0] for row in filtered]
    lex_results = [lexical_score_poi(req.query, p) for p in cand_pois]
    lex_scores = [r[0] for r in lex_results]

    if req.mode in {"semantic", "hybrid"}:
        sem_scores, sem_backend = semantic_scores_for_pois(req.query, cand_pois)
    else:
        sem_scores, sem_backend = [0.0] * len(cand_pois), "lexical-only"

    if req.mode == "hybrid":
        rrf_scores = reciprocal_rank_fusion(lex_scores, sem_scores)
        match_scores = [round(0.55 * lex_scores[i] + 0.45 * rrf_scores[i], 4) for i in range(len(cand_pois))]
    elif req.mode == "semantic":
        match_scores = sem_scores
    else:
        match_scores = lex_scores

    cards: list[POIEvidenceCard] = []
    for idx, (poi, dist_m, unknown_flags, open_state, opening_hours, price, fit, tags) in enumerate(filtered):
        m_score = match_scores[idx]
        # Skip completely unrelated non-must POIs in lexical mode
        if req.mode == "lexical" and m_score <= 0.0 and poi.id not in must_set:
            continue

        # Distance signal (1.0 when close, decays smoothly to 0 at radius)
        if dist_m is not None:
            dist_sig = max(0.0, 1.0 - (dist_m / max(1000.0, float(req.radius_m))))
            eta_sec = max(120, int(round(dist_m / 5.5)))
        else:
            dist_sig = 0.5
            eta_sec = None

        # Source freshness signal
        evs = evidence_by_poi.get(poi.id) or []
        valid_ev = next((e for e in evs if e.verification_status == "verified" and is_current_and_unexpired(e, check_now)), None)
        verified_at = valid_ev.verified_at if valid_ev else None
        source_url = (valid_ev.source_uri if valid_ev else None) or poi.source_url
        insight = insights.get(poi.id)
        trust = place_trust(poi, insight, evs, check_now)
        if trust == "verified":
            fresh_sig = 1.0
            confidence = "high"
        elif poi.verification_status == "verified":
            fresh_sig = 0.75
            confidence = "medium"
        else:
            fresh_sig = 0.35
            confidence = "low"
        if trust != "verified":
            unknown_flags.append("UNVERIFIED_SOURCE")

        # Rating prior (smoothed 3.5 prior)
        r_vals = ratings_by_poi.get(poi.id) or []
        if r_vals:
            r_avg = round(sum(r_vals) / len(r_vals), 2)
            smoothed = ((sum(r_vals) + 3.5 * 5.0) / (len(r_vals) + 5.0) - 1.0) / 4.0
        else:
            r_avg = None
            smoothed = 0.625

        rank_score = round(
            weights.intent_match * m_score
            + weights.distance * dist_sig
            + weights.freshness * fresh_sig
            + weights.rating * smoothed
            + weights.taste * fit
            + (0.25 if poi.id in must_set else 0.0),
            4,
        )
        reasons = list(lex_results[idx][1])
        if req.mode == "hybrid" and sem_scores[idx] >= 0.25:
            reasons.append(f"HYBRID_RRF({sem_backend})")
        if dist_m is not None and dist_m <= 1500:
            reasons.append(f"NEARBY_{dist_m}M")
        if trust == "verified":
            reasons.append("VERIFIED_FRESH_SOURCE")
        if poi.id in must_set:
            reasons.append("MUST_VISIT_PRESERVED")

        # Branch disambiguation for same-name POIs (M3-11)
        branch_label = None
        if name_counts[fold_vn(poi.name)] > 1:
            branch_label = f"{poi.address or poi.district or poi.ward_code or poi.id}"

        active_ent = next((e for e in (poi.entrances or []) if e.active and e.is_primary), None) or next(
            (e for e in (poi.entrances or []) if e.active), None
        )
        why, caution = taste_reasons(poi, insight, taste, extra_tags=tags) if taste else ([], None)
        cards.append(
            POIEvidenceCard(
                poi_id=poi.id,
                legacy_trip_place_id=legacy_map.get(poi.id),
                name=poi.name,
                branch_label=branch_label,
                category=poi.category,
                district=poi.district,
                ward=poi.ward_code,
                address=poi.address or "",
                latitude=poi.latitude,
                longitude=poi.longitude,
                entrance_id=active_ent.id if active_ent else None,
                entrance_label=active_ent.label if active_ent else None,
                price_vnd=None if price.basis == "level" else price.per_person_vnd,  # a reserve is never shown as a price
                price_unknown=price.basis == "unknown",
                cost_basis=price.basis,
                price_level=price.level,
                opening_hours=opening_hours,
                open_state=open_state,
                verified_at=verified_at,
                source_url=source_url,
                confidence=confidence,  # type: ignore[arg-type]
                verification_status=poi.verification_status,
                trust=trust,
                people_count=insight.people_count if insight else None,
                taste_reasons=why,
                taste_caution=caution,
                diet_note=diet_note(poi, insight, taste),
                unknown_flags=list(dict.fromkeys(unknown_flags)),
                rank_score=rank_score,
                rank_reasons=reasons,
                distance_m=dist_m,
                eta_sec=eta_sec,
                rating_avg=r_avg,
                rating_count=len(r_vals),
            )
        )

    cards.sort(key=lambda c: (-c.rank_score, c.distance_m if c.distance_m is not None else 999_999, c.poi_id))
    return M3RetrievalSearchResponse(
        mode=req.mode,
        semantic_backend=sem_backend,
        total_candidates=len(cards),
        items=cards[: req.limit],
    )
