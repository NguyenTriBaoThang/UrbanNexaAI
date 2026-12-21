"""Centralized module & experimental feature-flag registry for M0-30 continuous integration."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, WebSocketException
from starlette.requests import HTTPConnection

from app.core.config import Settings, settings
from app.core.errors import AppError


@dataclass(frozen=True, slots=True)
class FeatureFlagSpec:
    key: str
    module: str
    stability: str
    env_var: str
    description: str


FEATURE_CATALOG: tuple[FeatureFlagSpec, ...] = (
    FeatureFlagSpec("feature_m1_enabled", "M1", "stable", "FEATURE_M1_ENABLED", "POI catalog & QA module availability"),
    FeatureFlagSpec(
        "feature_m1_h3_experimental",
        "M1",
        "experimental",
        "FEATURE_M1_H3_EXPERIMENTAL",
        "Experimental H3 Res 9 automated density clustering & entrance snapping",
    ),
    FeatureFlagSpec("feature_m2_enabled", "M2", "stable", "FEATURE_M2_ENABLED", "Routing & matrix module availability"),
    FeatureFlagSpec(
        "feature_m2_matrix_v2",
        "M2",
        "experimental",
        "FEATURE_M2_MATRIX_V2",
        "Time-dependent multi-modal matrix v2 engine",
    ),
    FeatureFlagSpec("feature_m3_enabled", "M3", "stable", "FEATURE_M3_ENABLED", "AI Concierge & ranking module"),
    FeatureFlagSpec(
        "feature_m3_rag_streaming",
        "M3",
        "beta",
        "FEATURE_M3_RAG_STREAMING",
        "Conversational trip streaming + RAG enrichment",
    ),
    FeatureFlagSpec("feature_m4_enabled", "M4", "stable", "FEATURE_M4_ENABLED", "3D GeoViz & digital twin viewer"),
    FeatureFlagSpec(
        "feature_m4_geoviz_3d_tiles",
        "M4",
        "experimental",
        "FEATURE_M4_GEOVIZ_3D_TILES",
        "Experimental 3D city footprint extrusion tiles layer",
    ),
    FeatureFlagSpec("feature_m5_enabled", "M5", "stable", "FEATURE_M5_ENABLED", "Planner, bookings & B2B quotes"),
    FeatureFlagSpec(
        "feature_m5_b2b_quotes_live",
        "M5",
        "experimental",
        "FEATURE_M5_B2B_QUOTES_LIVE",
        "Live B2B quote payment settlement beyond sandbox preview",
    ),
    FeatureFlagSpec(
        "enable_bootstrap_ranker",
        "M3",
        "experimental",
        "ENABLE_BOOTSTRAP_RANKER",
        "Experimental ML bootstrap ranker overriding rule baseline",
    ),
)

_SPEC_BY_KEY = {spec.key: spec for spec in FEATURE_CATALOG}


def is_feature_enabled(flag_key: str, cfg: Settings | None = None) -> bool:
    """Resolve current boolean state for a registered feature flag."""
    active_cfg = cfg or settings
    if flag_key not in _SPEC_BY_KEY:
        raise KeyError(f"Unknown feature flag: {flag_key}")
    return bool(getattr(active_cfg, flag_key, False))


def feature_flags_snapshot(cfg: Settings | None = None) -> dict[str, bool]:
    """Return flat flag->enabled map safe to expose to UI shells and telemetry."""
    active_cfg = cfg or settings
    return {spec.key: bool(getattr(active_cfg, spec.key, False)) for spec in FEATURE_CATALOG}


def describe_feature_flags(cfg: Settings | None = None) -> list[dict[str, object]]:
    """Return full flag catalog including stability tier, owning module, and current state."""
    active_cfg = cfg or settings
    return [
        {
            "key": spec.key,
            "module": spec.module,
            "stability": spec.stability,
            "env_var": spec.env_var,
            "description": spec.description,
            "enabled": bool(getattr(active_cfg, spec.key, False)),
        }
        for spec in FEATURE_CATALOG
    ]


def require_feature(flag_key: str):
    """FastAPI dependency returning 503 FEATURE_DISABLED when an unstable module flag is off."""
    if flag_key not in _SPEC_BY_KEY:
        raise KeyError(f"Unknown feature flag: {flag_key}")

    def _guard(connection: HTTPConnection) -> None:
        if not is_feature_enabled(flag_key):
            if connection.scope["type"] == "websocket":
                raise WebSocketException(code=1013)
            # Even during a booking shutdown we must reconcile previously submitted payments.
            if flag_key == "feature_m5_enabled" and connection.url.path in {
                "/api/payments/vnpay/ipn",
                "/api/payments/momo/ipn",
                "/api/payments/vnpay/return",
                "/api/payments/momo/return",
            }:
                return
            spec = _SPEC_BY_KEY[flag_key]
            raise AppError(
                "FEATURE_DISABLED",
                f"Feature '{spec.key}' ({spec.module}, {spec.stability}) is currently disabled by configuration.",
                status_code=503,
                diagnostics={"feature_flag": spec.key, "module": spec.module, "stability": spec.stability},
            )

    return Depends(_guard)
