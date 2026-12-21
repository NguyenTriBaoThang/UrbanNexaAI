"""Deterministic pilot fixtures for 4 HCMC wards (2025 2-tier) and historical District 1 (2016 3-tier)."""

from __future__ import annotations

from datetime import datetime, timezone

from app.schemas.catalog_admin import (
    AdminUnitImportItem,
    AdminUnitImportPayload,
    BoundaryDatasetImportPayload,
    BoundaryFeatureInput,
    UnitTransitionBatchPayload,
    UnitTransitionItem,
)

PILOT_HISTORICAL_VERSION = "2016.01"
PILOT_CURRENT_VERSION = "2025.07"


def _rect_polygon(min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> dict:
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [min_lon, min_lat],
                [max_lon, min_lat],
                [max_lon, max_lat],
                [min_lon, max_lat],
                [min_lon, min_lat],
            ]
        ],
    }


def build_historical_units_payload() -> AdminUnitImportPayload:
    """Historical 3-tier catalog: TP.HCM -> Quận 1 (is_historical=True) -> 4 old wards."""
    return AdminUnitImportPayload(
        version=PILOT_HISTORICAL_VERSION,
        source_name="UrbanNexaAI Pilot Historical Registry (2016)",
        source_uri="https://urbannexa.ai/fixtures/admin-units-2016",
        units=[
            AdminUnitImportItem(
                code="79",
                name="Thành phố Hồ Chí Minh",
                level="province",
                is_historical=True,
                status="historical",
            ),
            AdminUnitImportItem(
                code="760",
                name="Quận 1",
                level="district",
                parent_code="79",
                is_historical=True,
                status="historical",
            ),
            AdminUnitImportItem(
                code="26734",
                name="Phường Tân Định",
                level="ward",
                parent_code="760",
                is_historical=True,
                status="historical",
            ),
            AdminUnitImportItem(
                code="26740",
                name="Phường Bến Nghé",
                level="ward",
                parent_code="760",
                is_historical=True,
                status="historical",
            ),
            AdminUnitImportItem(
                code="26743",
                name="Phường Bến Thành",
                level="ward",
                parent_code="760",
                is_historical=True,
                status="historical",
            ),
            AdminUnitImportItem(
                code="26752",
                name="Phường Cầu Ông Lãnh",
                level="ward",
                parent_code="760",
                is_historical=True,
                status="historical",
            ),
        ],
    )


def build_current_pilot_units_payload() -> AdminUnitImportPayload:
    """Current 2-tier catalog: TP.HCM -> directly 4 pilot wards (no district required, leading zeros preserved)."""
    return AdminUnitImportPayload(
        version=PILOT_CURRENT_VERSION,
        source_name="UrbanNexaAI Pilot 2-Tier Administrative Catalog (2025)",
        source_uri="https://urbannexa.ai/fixtures/admin-units-2025",
        units=[
            AdminUnitImportItem(
                code="079",
                name="Thành phố Hồ Chí Minh",
                level="province",
                is_historical=False,
                status="active",
            ),
            AdminUnitImportItem(
                code="07901",
                name="Phường Tân Định",
                level="ward",
                parent_code="079",
                is_historical=False,
                status="active",
            ),
            AdminUnitImportItem(
                code="07902",
                name="Phường Sài Gòn",
                level="ward",
                parent_code="079",
                is_historical=False,
                status="active",
            ),
            AdminUnitImportItem(
                code="07903",
                name="Phường Bến Thành",
                level="ward",
                parent_code="079",
                is_historical=False,
                status="active",
            ),
            AdminUnitImportItem(
                code="07904",
                name="Phường Cầu Ông Lãnh",
                level="ward",
                parent_code="079",
                is_historical=False,
                status="active",
            ),
        ],
    )


def build_current_pilot_boundaries_payload(*, publish: bool = True) -> BoundaryDatasetImportPayload:
    """Contiguous, non-overlapping, gap-free pilot polygons covering the 4 wards & landmark coordinates."""
    cau_ong_lanh = {
        "type": "Polygon",
        "coordinates": [
            [
                [106.684, 10.764],
                [106.715, 10.764],
                [106.715, 10.774],
                [106.699, 10.774],
                [106.699, 10.771],
                [106.684, 10.771],
                [106.684, 10.764],
            ]
        ],
    }
    return BoundaryDatasetImportPayload(
        version=PILOT_CURRENT_VERSION,
        source_name="UrbanNexaAI Pilot Boundary Fixture",
        source_uri="https://urbannexa.ai/fixtures/boundaries-2025",
        license="ODbL-1.0",
        crs="EPSG:4326",
        valid_from=datetime(2025, 7, 1, 0, 0, tzinfo=timezone.utc),
        check_overlaps=True,
        check_gaps=True,
        publish=publish,
        features=[
            BoundaryFeatureInput(unit_code="07901", geometry=_rect_polygon(106.684, 10.784, 106.715, 10.796)),
            BoundaryFeatureInput(unit_code="07902", geometry=_rect_polygon(106.699, 10.774, 106.715, 10.784)),
            BoundaryFeatureInput(unit_code="07903", geometry=_rect_polygon(106.684, 10.771, 106.699, 10.784)),
            BoundaryFeatureInput(unit_code="07904", geometry=cau_ong_lanh),
        ],
    )


def build_pilot_transition_payload() -> UnitTransitionBatchPayload:
    """Lineage transitions mapping historical District 1 wards to the 4 current pilot wards."""
    return UnitTransitionBatchPayload(
        old_version=PILOT_HISTORICAL_VERSION,
        new_version=PILOT_CURRENT_VERSION,
        effective_at=datetime(2025, 7, 1, 0, 0, tzinfo=timezone.utc),
        legal_ref="pilot-2025-reorg",
        apply_to_pois=True,
        transitions=[
            UnitTransitionItem(old_unit_code="26734", new_unit_code="07901", transition_type="rename"),
            UnitTransitionItem(old_unit_code="26740", new_unit_code="07902", transition_type="merge"),
            UnitTransitionItem(old_unit_code="26743", new_unit_code="07903", transition_type="merge"),
            UnitTransitionItem(old_unit_code="26752", new_unit_code="07904", transition_type="merge"),
        ],
    )
