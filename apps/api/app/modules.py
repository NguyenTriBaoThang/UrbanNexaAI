"""Authoritative backend module boundary registry for UrbanNexaAI (M0-17).

Defines ownership and allowed dependency edges across core, catalog (M1),
routing (M2), chat/ai (M3), geoviz (M4), planner/b2b (M5), and admin_ops.
"""

from __future__ import annotations

MODULE_OWNERS = {
    "core": "M0",
    "admin_ops": "M0",
    "catalog": "M1",
    "routing": "M2",
    "chat": "M3",
    "geoviz": "M4",
    "planner": "M5",
}

ALLOWED_MODULE_DEPENDENCIES: dict[str, set[str]] = {
    # M0 Core foundation must stay independent of M1-M5 business domains.
    "core": set(),
    # M1 Catalog / POI QA exposes data to M2-M5.
    "catalog": {"core"},
    # M2 Routing & Weather/Flood matrix depends only on core config/adapters.
    "routing": {"core"},
    # M4 3D GeoViz links landmarks to catalog POIs.
    "geoviz": {"core", "catalog"},
    # M3 AI Concierge & Ranking uses catalog + planner feasibility + routing/geoviz context.
    "chat": {"core", "catalog", "routing", "planner", "geoviz"},
    # M5 Planner, Bookings & B2B Quotes orchestrates catalog, routing, and ranker gates.
    "planner": {"core", "catalog", "routing", "chat"},
    # Cross-cutting Admin/Ops orchestration routers (explicitly isolated from core).
    "admin_ops": {"core", "catalog", "routing", "chat", "geoviz", "planner"},
}

# Documented pre-existing cross-module imports preserved without risky refactor prior to M1-M5.
LEGACY_BOUNDARY_EXCEPTIONS: set[tuple[str, str, str]] = {
    ("app/api/dependencies.py", "core", "chat"),
    ("app/api/dependencies.py", "core", "planner"),
    ("app/api/routes/rbac.py", "core", "admin_ops"),
    ("app/api/routes/auth.py", "core", "planner"),
    ("app/api/routes/catalog.py", "catalog", "chat"),
    ("app/api/routes/catalog.py", "catalog", "planner"),
    ("app/api/routes/place_reviews.py", "catalog", "planner"),
    ("app/api/routes/admin_bot.py", "catalog", "planner"),
    # Whether opening hours have lapsed is decided in one place (place_facts), so routing asks the catalog.
    ("app/services/routing_corridor.py", "routing", "catalog"),
    ("app/services/routing_entrances.py", "routing", "catalog"),
}


def classify_app_file(rel_path: str) -> str:
    """Map an apps/api/app relative path to its architectural boundary domain."""
    p = rel_path.replace("\\", "/").lstrip("/")
    if p.startswith("app/"):
        p = p[4:]

    if p in {
        "api/routes/admin.py",
        "api/routes/ops.py",
        "api/routes/analytics.py",
        "api/routes/site_content.py",
        "api/routes/admin_geo_catalog.py",
        "api/routes/admin_digital_twin.py",
    }:
        return "admin_ops"

    # Trip planning consumes catalog data, even when the planner file name contains "catalog".
    if p == "services/trip/catalog_plan.py":
        return "planner"

    if p == "api/dependencies.py":
        return "core"

    if any(
        k in p
        for k in (
            "core/",
            "db/",
            "auth/",
            "authn",
            "auth_cookies",
            "guards",
            "permissions",
            "rbac",
            "session_service",
            "mfa_service",
            "account_tokens",
            "auth_runtime",
            "rate_limit",
            "notifications",
            "health",
            "push_notifications",
            "integration_config",
            "audit",
            "models/",
            "schemas/",
            "main.py",
            "__init__.py",
        )
    ):
        return "core"

    if any(
        k in p
        for k in (
            "catalog",
            "places_admin",
            "admin_bot",
            "place_import",
            "place_review",
            "place_label",
            "place_facts",
            "poi_contributions",
            "evidence_service",
            "pilot_area",
            "experience_repository",
            "experience_service",
            "external_ratings",
            "adapters/places/",
        )
    ):
        return "catalog"

    if any(k in p for k in ("routing", "goong", "open_meteo", "flood_model")):
        return "routing"

    if any(
        k in p
        for k in (
            "services/m3/",
            "services/assistant",
            "routes/assistant",
            "chat",
            "api/routes/ai.py",
            "api/routes/ml.py",
            "recommendations",
            "prompt",
            "ranker",
            "e5_search",
            "offline_chat",
            "adapters/llm/",
            "intent_",
            "ml_ranker",
            "ranking_service",
        )
    ):
        return "chat"

    if any(k in p for k in ("models_3d", "meshy", "landmark_stories", "journey")):
        return "geoviz"

    if any(
        k in p
        for k in (
            "services/m5/",
            "planner",
            "trip",
            "booking",
            "provider",
            "operator",
            "quote",
            "replan",
            "availability",
            "explanation",
            "vnpay",
            "momo",
            "ticket_service",
            "collaboration",
            "review",
            "plan_preview",
            "bot_service",
            "itinerary_suggestions",
            "rate_cards",
        )
    ):
        return "planner"

    return "core"
