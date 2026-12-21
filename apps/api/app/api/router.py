"""Authoritative modular FastAPI router registry grouped by M0-M5 boundaries."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import APIRouter, FastAPI

from app.api.routes import (
    admin,
    admin_bot,
    admin_digital_twin,
    admin_geo_catalog,
    ai,
    analytics,
    auth,
    bookings,
    catalog,
    catalog_geo,
    chat,
    collaboration,
    health,
    journey,
    landmark_stories,
    meshy,
    mfa,
    ml,
    models_3d,
    models_3d_scene,
    operator,
    operator_quotes,
    operator_rate_cards,
    operator_reconcile,
    ops,
    place_reviews,
    place_sources,
    places_admin,
    places_admin_boundaries,
    planner,
    provider,
    public_quotes,
    push_notifications,
    rbac,
    recommendations,
    reviews,
    routing,
    site_content,
    trips,
)
from app.core.feature_flags import require_feature


@dataclass(frozen=True, slots=True)
class RouterMount:
    module: str
    router: APIRouter
    prefix: str = ""


MODULE_ROUTERS: tuple[RouterMount, ...] = (
    # M0 Core & Platform Operations
    RouterMount("M0", health.router),
    RouterMount("M0", ops.router),
    RouterMount("M0", push_notifications.router),
    RouterMount("M0", auth.router),
    RouterMount("M0", mfa.router),
    RouterMount("M0", rbac.router),
    RouterMount("M0", analytics.router),
    RouterMount("M0", site_content.router),
    # M1 POI Data & Admin QA
    RouterMount("M1", catalog.router),
    RouterMount("M1", catalog_geo.router),
    RouterMount("M1", admin_geo_catalog.router),
    RouterMount("M1", places_admin.router),
    RouterMount("M1", places_admin_boundaries.router),
    RouterMount("M1", place_sources.router),
    RouterMount("M1", admin.router),
    RouterMount("M1", admin_bot.router),
    RouterMount("M1", place_reviews.router),
    RouterMount("M1", reviews.router),
    # M2 Routing, Weather & Flood Risk
    RouterMount("M2", routing.router),
    # M3 AI Concierge & Ranking
    RouterMount("M3", chat.router),
    RouterMount("M3", ai.router),
    RouterMount("M3", ml.router),
    RouterMount("M3", recommendations.router),
    # M4 3D GeoViz & Digital Twin
    RouterMount("M4", journey.router),
    RouterMount("M4", landmark_stories.router),
    RouterMount("M4", meshy.router),
    RouterMount("M4", models_3d.router, prefix="/api"),
    RouterMount("M4", models_3d_scene.router),
    RouterMount("M4", admin_digital_twin.router),
    # M5 Planner, Bookings, Provider & B2B Quotes
    RouterMount("M5", planner.router),
    RouterMount("M5", trips.router),
    RouterMount("M5", bookings.router),
    RouterMount("M5", collaboration.router),
    RouterMount("M5", provider.router),
    RouterMount("M5", operator.router),
    RouterMount("M5", operator_rate_cards.router),
    RouterMount("M5", operator_quotes.router),
    RouterMount("M5", operator_reconcile.router),
    RouterMount("M5", public_quotes.router),
)


def register_module_routers(app: FastAPI) -> dict[str, int]:
    """Mount every module router while preserving legacy route prefixes and OpenAPI paths."""
    counts: dict[str, int] = {}
    for mount in MODULE_ROUTERS:
        dependencies = [] if mount.module == "M0" else [require_feature(f"feature_{mount.module.lower()}_enabled")]
        app.include_router(mount.router, prefix=mount.prefix, dependencies=dependencies)
        counts[mount.module] = counts.get(mount.module, 0) + 1
    return counts
