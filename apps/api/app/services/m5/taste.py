"""How a place fits the visitor's taste and pace, and what visitor stories say about when to go."""

from __future__ import annotations

from collections.abc import Iterable

from app.core.enums import normalize_intent_tag
from app.models.entities import POI
from app.models.insight_entities import PlaceInsight
from app.schemas.m5_planner import StopReason, TripTaste
from app.services.m5.simulator import CandidateNode
from app.services.place_insights import DIET_NOTE, LABELS

MAIN_MEAL_ROLES = {"an_sang", "an_trua", "an_toi"}

# Hours of the day; 24 means midnight. Suggestions only: never shown as opening hours.
_ROLE_WINDOWS: dict[str, tuple[float, float]] = {
    "an_sang": (6, 10), "an_trua": (10.5, 14), "an_toi": (17, 21.5), "an_vat": (14, 21),
    "ca_phe": (7, 22), "nhau": (16, 23.5), "bar": (18, 24), "nhac": (18, 24), "karaoke": (14, 24),
    "cong_vien": (6, 20), "tam_linh": (7, 17), "the_thao": (6, 21),
    **dict.fromkeys(["mua_sam", "cho"], (9, 20)),
    **dict.fromkeys(["bao_tang", "trien_lam", "tham_quan"], (8, 17)),
    **dict.fromkeys(["vui_choi", "rap_phim", "thu_gian"], (9, 21)),
}
# A "khung" label opens more hours only when a visitor actually went then ("ke").
_LABEL_WINDOWS = {"khung:sang": (7, 11), "khung:chieu": (13, 17), "khung:toi": (18, 21.5), "khung:dem": (21, 24)}
_ANY_TIME = (8, 21)

# The kind of place behind each "gu" label, for places no story describes.
# It also reads saved requests: select-and-hold stores the likes, so their `intent_weights` hold "gu" codes.
INTEREST_GROUP = {
    "an_uong": "food", "ca_phe": "coffee", "thien_nhien": "nature", "chup_anh": "sightseeing", "mua_sam": "shopping",
    **dict.fromkeys(["nhau", "bar_nhac", "vui_choi", "the_thao"], "entertainment"),
    **dict.fromkeys(["lich_su", "nghe_thuat", "tam_linh"], "culture"),
}
# Map tags that name the thing itself, for places filed under a broader kind such as "tham-quan". A final ":" takes any value.
_INTEREST_TAGS = {
    "lich_su": ("tourism:museum", "historic:"),
    "nghe_thuat": ("tourism:gallery", "tourism:artwork", "amenity:theatre"),
    "tam_linh": ("amenity:place_of_worship",),
    "mua_sam": ("amenity:marketplace", "shop:mall", "shop:books"),
}
_GROUP_NAMES = {
    "food": ("ăn uống", "food"), "coffee": ("cà phê", "coffee"), "entertainment": ("giải trí", "entertainment"),
    "culture": ("văn hoá", "culture"), "nature": ("thiên nhiên", "nature"), "sightseeing": ("tham quan", "sightseeing"),
    "shopping": ("mua sắm", "shopping"), "handicraft": ("thủ công", "handicraft"), "relaxation": ("thư giãn", "relaxation"),
}
# (lowest fit, added to the fit of the kind of place): a label never ranks a place below the same one without it.
_INTEREST_FIT = {"ke": (0.9, 0.05), "suy": (0.7, 0.0)}
_HOURS_PER_STOP = {"thong_tha": 3, "vua": 2, "day": 1.5}
_MATCH_BONUS = {"ke": 0.1, "suy": 0.05}
_AVOID_PENALTY = {"ke": 0.2, "suy": 0.1}
# {} is the label's name. Only "ke" may speak for visitors; "suy" is our guess and must read like one.
_WORDING = {
    ("ai", "ke"): ("Người kể hay đi {}", "How visitors went: {}"),
    ("ai", "suy"): ("Có thể hợp với chuyến đi {}", "May suit: {}"),
    ("gu", "ke"): ("Người kể tới vì {}", "What visitors went for: {}"),
    ("gu", "suy"): ("Có thể hợp với gu {}", "May suit an interest in: {}"),
    ("la", "ke"): ("Có người kể {}", "Visitors who went: {}"),
    ("la", "suy"): ("Có thể hợp với người {}", "May suit: {}"),
    ("kk", "ke"): ("Người kể thấy không gian {}", "Visitors found it {}"),
    ("kk", "suy"): ("Không gian có thể {}", "May be {}"),
    ("ngai", "ke"): ("Người kể nhắc: {}", "Visitors mentioned: {}"),
    ("ngai", "suy"): ("Có thể {}", "Worth checking: {}"),
}


def suggested_windows(roles: list[str], labels: dict[str, str]) -> list[tuple[float, float]]:
    """Merged hour windows to visit a place whose opening hours are unknown."""
    windows = [_ROLE_WINDOWS[role] for role in roles if role in _ROLE_WINDOWS]
    windows += [window for label, window in _LABEL_WINDOWS.items() if labels.get(label) == "ke"]
    merged: list[tuple[float, float]] = []
    for start, end in sorted(windows or [_ANY_TIME]):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def canonical_group(tag: str) -> str:
    low = (tag or "").strip().lower()
    mapping = {
        "thủ_công": "handicraft",
        "thu_cong": "handicraft",
        "craft": "handicraft",
        "ẩm_thực": "food",
        "am_thuc": "food",
        "dining": "food",
        "văn_hóa": "culture",
        "van_hoa": "culture",
        "heritage": "culture",
        "thư_giãn": "relaxation",
        "thu_gian": "relaxation",
        "wellness": "relaxation",
        "cafe": "coffee",
        "ca_phe": "coffee",
        "an-uong": "food",
        "giai-tri": "entertainment",
        "tham-quan": "sightseeing",
    }
    return mapping.get(low, normalize_intent_tag(low) if low else "general")


def is_outdoor_place(category: str) -> bool:
    """Whether a visit to this kind of place depends on the weather."""
    return canonical_group(category) in {"nature", "park"}


def catalog_fits(
    *,
    category: str,
    tags: list[str],
    interests: Iterable[str],
    quality_score: float,
) -> dict[str, float]:
    """How well the kind of place, its tags and its quality fit each interest, leaving visitor stories aside."""
    normalized_tags = {canonical_group(t) for t in tags if t}
    cat_norm = canonical_group(category)
    normalized_tags.add(cat_norm)
    raw_tags = {t.strip().lower() for t in tags if t}
    raw_tags.add((category or "").strip().lower())

    fits: dict[str, float] = {}
    for req_key in interests:
        req_norm = canonical_group(INTEREST_GROUP.get(req_key, req_key))
        req_low = req_key.strip().lower()
        named = any(
            tag == wanted or (wanted.endswith(":") and tag.startswith(wanted))
            for wanted in _INTEREST_TAGS.get(req_key, ()) for tag in raw_tags
        )
        if req_key == "general":
            fits[req_key] = round(max(0.55, min(1.0, quality_score)), 4)
        elif named or req_low in raw_tags or req_norm in normalized_tags:
            # Strong primary match when the category or a map tag matches directly, slightly lower for secondary tag
            base = 0.92 if (named or req_norm == cat_norm or req_low == (category or "").strip().lower()) else 0.80
            fits[req_key] = round(min(1.0, base * 0.85 + quality_score * 0.15), 4)
        else:
            fits[req_key] = 0.0
    return fits


def taste_fits(
    poi: POI,
    insight: PlaceInsight | None,
    taste: TripTaste,
    quality: float,
    *,
    interests: Iterable[str] = (),
    extra_tags: Iterable[str] = (),
) -> dict[str, float]:
    """Fit 0 to 1 per interest: `taste.likes`, else `interests`, else "general".

    A label the place does not have is unknown, so it neither adds nor takes away.
    """
    labels = insight.labels if insight else {}
    base = catalog_fits(
        category=poi.category, tags=[*(poi.tags or []), *extra_tags],
        interests=taste.likes or list(interests) or ["general"], quality_score=quality,
    )
    shift = sum(
        max((_MATCH_BONUS.get(labels.get(code), 0.0) for code in codes), default=0.0)
        for codes in ([f"ai:{taste.companions}"], [f"la:{taste.identity}"], [f"kk:{vibe}" for vibe in taste.vibe])
    )
    if taste.identity == "lan_dau" and poi.is_landmark:
        shift += 0.1
    shift -= sum(_AVOID_PENALTY.get(labels.get(f"ngai:{code}"), 0.0) for code in taste.avoid)
    fits = {}
    for key, fit in base.items():
        floor, extra = _INTEREST_FIT.get(labels.get(f"gu:{key}"), (0.0, 0.0))
        own = max(floor, fit + extra)
        # Interests alone decide whether a place is relevant; the other answers only move one that is.
        fits[key] = round(max(0.0, min(1.0, own + shift)), 4) if own else 0.0
    return fits


def interests_met(interests: set[str], poi: POI, insight: PlaceInsight | None, tags: Iterable[str]) -> set[str]:
    """Which of the interests a stop serves, judged as the plan judges them. `tags` are those of its experience, if any."""
    fits = taste_fits(poi, insight, TripTaste(), 1.0, interests=interests, extra_tags=tags)
    return {interest for interest in interests if fits.get(interest)}


def label_reasons(codes: Iterable[str], labels: dict[str, str]) -> list[StopReason]:
    """One sentence per label the place has, what visitors said first."""
    found = []
    for code in codes:
        wording = _WORDING.get((code.split(":")[0], labels.get(code)))
        if wording:
            names = (LABELS[code]["vi"], LABELS[code]["en"])
            vi, en = (text.format(name[0].lower() + name[1:]) for text, name in zip(wording, names))
            found.append(StopReason(code=code, vi=vi, en=en, source=labels[code]))
    return sorted(found, key=lambda reason: reason.source != "ke")


def taste_reasons(
    poi: POI, insight: PlaceInsight | None, taste: TripTaste, *, extra_tags: Iterable[str] = ()
) -> tuple[list[StopReason], StopReason | None]:
    """Up to two reasons the place suits the visitor, and one thing they asked to avoid that it is known for."""
    labels = insight.labels if insight else {}
    reasons = label_reasons([
        f"ai:{taste.companions}", *(f"gu:{like}" for like in taste.likes),
        f"la:{taste.identity}", *(f"kk:{vibe}" for vibe in taste.vibe),
    ], labels)
    if taste.identity == "lan_dau" and poi.is_landmark:
        reasons.append(StopReason(
            code="landmark", vi="Địa danh, hợp cho lần đầu tới Sài Gòn", en="A landmark, for a first time in Saigon", source="catalog",
        ))
    # Name the kind of place, never the interest: a cinema is entertainment, which does not make it a place to drink.
    unlabelled = [like for like in taste.likes if f"gu:{like}" not in labels]
    fits = catalog_fits(category=poi.category, tags=[*(poi.tags or []), *extra_tags], interests=unlabelled, quality_score=1.0)
    for group in dict.fromkeys(INTEREST_GROUP.get(like, like) for like, fit in fits.items() if fit):
        vi, en = _GROUP_NAMES[group]
        reasons.append(StopReason(code=group, vi=f"Gần với gu của bạn: {vi}", en=f"Close to your taste: {en}", source="catalog"))
    return reasons[:2], next(iter(label_reasons((f"ngai:{code}" for code in taste.avoid), labels)), None)


def is_main_meal(poi: POI, insight: PlaceInsight | None) -> bool:
    return bool(MAIN_MEAL_ROLES & set(insight.roles or [])) if insight else canonical_group(poi.category) == "food"


def diet_note(poi: POI, insight: PlaceInsight | None, taste: TripTaste | None) -> str | None:
    return DIET_NOTE if taste and taste.vegetarian and is_main_meal(poi, insight) else None


def pick_by_taste(nodes: list[CandidateNode], keys: list[str], limit: int) -> list[CandidateNode]:
    """Let each interest in turn take its best place left; places that fit none of them get the seats left over."""
    queues = [
        iter(sorted(
            (n for n in nodes if n.group_fits.get(key, 0.0) > 0),
            key=lambda n: (-n.group_fits[key], -n.quality_score, n.node_id),
        ))
        for key in keys
    ]
    picked: dict[str, CandidateNode] = {}
    while queues:
        for queue in list(queues):
            node = next((n for n in queue if n.node_id not in picked), None)
            if node is None:
                queues.remove(queue)
            else:
                picked[node.node_id] = node
    rest = sorted((n for n in nodes if n.node_id not in picked), key=lambda n: (-n.quality_score, n.node_id))
    return [*picked.values(), *rest][:limit]


def pace_stops(pace: str, hours: float, must_count: int) -> tuple[int, int]:
    """Fewest and most stops for a pace. The most always leaves room for every required place."""
    fewest = max(1, min(6, int(hours / _HOURS_PER_STOP[pace])))
    return fewest, max(min(6, fewest + 1), must_count)
