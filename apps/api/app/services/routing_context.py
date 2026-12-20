"""M2-21, M2-22 & M2-23: Honest context adapter, conditional road-trip corridor, and EV scaffold."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.config import settings
from app.db.spatial import geodesic_distance_meters
from app.schemas.routing import EVEstimateRequest, RoutingContextSnapshot
from app.services.flood_model_service import flood_model_service
from app.services.open_meteo_service import OpenMeteoUnavailable, current_conditions


def fetch_routing_context(latitude: float, longitude: float, *, allow_network: bool = True) -> RoutingContextSnapshot:
    """Return weather/AQI/traffic/flood context with explicit source, expiry, and unknown defaults."""
    flood_status = flood_model_service.status()
    flood_block = {
        "status": "ok" if flood_status.get("deployment_allowed") else "unknown",
        "risk_state": "unknown",
        "is_realtime": False,
        "deployment_allowed": bool(flood_status.get("deployment_allowed")),
        "model_version": flood_status.get("model_version"),
        "reason": None if flood_status.get("deployment_allowed") else flood_status.get("block_reason"),
    }
    traffic_block = {
        "status": "unknown",
        "source": None,
        "is_realtime": False,
        "expires_at": None,
        "reason": "NO_LICENSED_TRAFFIC_FEED",
    }

    if not allow_network or settings.app_env.lower() == "test":
        return RoutingContextSnapshot(
            status="unknown",
            source=None,
            observed_at=None,
            expires_at=None,
            is_realtime=False,
            weather=None,
            air_quality=None,
            traffic=traffic_block,
            flood=flood_block,
        )

    try:
        cond = current_conditions(latitude, longitude)
    except OpenMeteoUnavailable:
        return RoutingContextSnapshot(
            status="unknown",
            source="Open-Meteo",
            observed_at=None,
            expires_at=None,
            is_realtime=False,
            weather=None,
            air_quality=None,
            traffic=traffic_block,
            flood=flood_block,
        )

    raw_obs = cond.get("observed_at")
    try:
        obs_dt = datetime.fromisoformat(str(raw_obs).replace("Z", "+00:00"))
        if obs_dt.tzinfo is None:
            obs_dt = obs_dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        obs_dt = datetime.now(timezone.utc)
    expires_at = obs_dt + timedelta(seconds=settings.open_meteo_cache_ttl_seconds)
    now = datetime.now(timezone.utc)
    status = "stale" if expires_at <= now else "ok"

    return RoutingContextSnapshot(
        status=status,
        source="Open-Meteo (model forecast, not live road sensor)",
        observed_at=obs_dt,
        expires_at=expires_at,
        # Open-Meteo is a numerical model feed; never label it realtime sensor traffic.
        is_realtime=False,
        weather={
            "temperature_c": cond.get("temperature_c"),
            "rain_mm_per_hour": cond.get("rain_mm_per_hour"),
            "precipitation_mm": cond.get("precipitation_mm"),
            "weather_code": cond.get("weather_code"),
            "wind_speed_kmh": cond.get("wind_speed_kmh"),
            "attribution": cond.get("attribution"),
            "source_url": cond.get("weather_source_url"),
        },
        air_quality=cond.get("air_quality"),
        traffic=traffic_block,
        flood=flood_block,
    )


# M2-22 (P2 conditional): Reference waypoints along CT01 / QL20 corridor (TP.HCM -> Đà Lạt).
_HCMC_DALAT_WAYPOINTS: tuple[tuple[str, float, float, str], ...] = (
    ("Chợ Bến Thành (TP.HCM)", 10.7725, 106.6980, "urban_origin"),
    ("Nút giao Dầu Giây (CT01 / QL20)", 10.9557, 107.1294, "highway_junction"),
    ("Định Quán (QL20)", 11.2022, 107.3502, "corridor_town"),
    ("Bảo Lộc (Lâm Đồng)", 11.5479, 107.8077, "mountain_pass_gate"),
    ("Di Linh (QL20)", 11.5844, 108.0757, "corridor_town"),
    ("Đức Trọng / Liên Khương", 11.7376, 108.3749, "plateau_junction"),
    ("Hồ Xuân Hương (Đà Lạt)", 11.9404, 108.4583, "destination"),
)


def get_road_trip_corridor() -> dict:
    """Return conditional P2 TP.HCM-Đà Lạt corridor scaffold with cumulative km chainage."""
    waypoints = []
    cumulative_km = 0.0
    prev: tuple[float, float] | None = None
    for idx, (label, lat, lon, role) in enumerate(_HCMC_DALAT_WAYPOINTS):
        if prev is not None:
            seg_km = geodesic_distance_meters(prev[0], prev[1], lat, lon) / 1000.0
            cumulative_km += seg_km
        else:
            seg_km = 0.0
        waypoints.append(
            {
                "seq": idx,
                "name": label,
                "latitude": lat,
                "longitude": lon,
                "role": role,
                "segment_great_circle_km": round(seg_km, 2),
                "chainage_km": round(cumulative_km, 2),
            }
        )
        prev = (lat, lon)

    return {
        "corridor_id": "hcmc-dalat-ql20",
        "priority": "P2",
        "status": "conditional_p2_scaffold",
        "pilot_accepted": False,
        "enabled_for_production": False,
        "directed_legs": [
            {"from_seq": i, "to_seq": i + 1, "direction": "outbound"}
            for i in range(len(waypoints) - 1)
        ]
        + [
            {"from_seq": i + 1, "to_seq": i, "direction": "return"}
            for i in range(len(waypoints) - 1)
        ],
        "waypoints": waypoints,
        "total_chainage_km": round(cumulative_km, 2),
        "distance_note": "Great-circle reference chainage only; not road-routed distance.",
        "source_attribution": "OpenStreetMap / CT01-QL20 corridor reference points (ODbL-1.0).",
    }


def estimate_ev_trip(request: EVEstimateRequest) -> dict:
    """M2-23 (P2 conditional): Illustrative energy estimator with explicit insufficient-data guard."""
    distance_km = request.distance_m / 1000.0
    energy_needed_kwh = round((distance_km / 100.0) * request.consumption_kwh_per_100km, 2)
    available_kwh = round(request.battery_kwh * (request.current_soc_pct / 100.0), 2)
    remaining_kwh = round(available_kwh - energy_needed_kwh, 2)
    remaining_soc_pct = round(max(0.0, (remaining_kwh / request.battery_kwh) * 100.0), 1)
    needs_charge = remaining_kwh < (0.15 * request.battery_kwh)
    return {
        "priority": "P2",
        "status": "conditional_insufficient_station_data",
        "data_sufficient": False,
        "live_charger_status_supported": False,
        "connector_type": request.connector_type,
        "distance_km": round(distance_km, 2),
        "estimated_energy_kwh": energy_needed_kwh,
        "available_energy_kwh": available_kwh,
        "estimated_arrival_soc_pct": remaining_soc_pct,
        "charging_stop_recommended": needs_charge,
        "stations": [],
        "warning": (
            "Illustrative flat-terrain consumption estimate only. Verified real-time charging "
            "station availability and compatibility feed is not yet connected."
        ),
    }
