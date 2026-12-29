"""The road between two places of the catalog: its real length, its time and its shape for the map."""
from datetime import datetime, timezone
from math import ceil
from typing import Callable, Literal

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.schemas.routing import RouteEndpoint, RouteRequest, RouteResult
from app.services.routing_cache import routing_cache
from app.services.routing_service import resolve_route, walking_provider
from app.services.trip.domain import Place
from app.services.trip.rules import SPEED_KMH

RoadMode = Literal["motorcycle", "car", "walking"]
KEEP_S = 24 * 3600  # the browser keeps a road as long


class Road(BaseModel):
    distance_m: int
    duration_sec: int
    coordinates: list[tuple[float, float]]  # [lon, lat] in travel order
    credit: str
    by_vehicle: bool = False  # a walk measured along the motorbike road, because no pedestrian network covers it


class NoRoad(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def between(db: Session, a: Place, b: Place, mode: RoadMode, spend: Callable[[], None] = lambda: None) -> Road:
    """Never a straight line: raises NoRoad instead. `spend` runs before a paid lookup, and may refuse it."""
    if (a.lat, a.lon) == (b.lat, b.lon):
        return Road(distance_m=0, duration_sec=0, coordinates=[(a.lon, a.lat), (b.lon, b.lat)], credit="")
    key = f"trip-road:{mode}:{a.lat:.6f},{a.lon:.6f}:{b.lat:.6f},{b.lon:.6f}"
    if kept := routing_cache.get(key):
        return Road.model_validate(kept)
    if mode != "walking":
        spend()
        road = _road(_ask(db, a, b, mode))
    else:
        road = _walk(db, a, b, spend)
    routing_cache.set(key, road.model_dump(mode="json"), ttl_seconds=KEEP_S)
    return road


def _walk(db: Session, a: Place, b: Place, spend: Callable[[], None]) -> Road:
    if walking_provider() is not None:
        result = _ask(db, a, b, "walking")
        if result.status == "ok":
            return _road(result)
    # One-way streets do not bind a walker, so the shorter of the two directions is nearer to the walk.
    there, back = None, None
    try:
        there = between(db, a, b, "motorcycle", spend)
    except NoRoad as error:
        if error.code != "NO_ROUTE":
            raise
    try:
        back = between(db, b, a, "motorcycle", spend)
    except NoRoad:
        if there is None:
            raise
    if there is None or (back is not None and back.distance_m < there.distance_m):
        there = back.model_copy(update={"coordinates": back.coordinates[::-1]})
    return there.model_copy(update={"duration_sec": ceil(there.distance_m / (SPEED_KMH["walk"] / 3.6)), "by_vehicle": True})


def _ask(db: Session, a: Place, b: Place, mode: RoadMode) -> RouteResult:
    ends = [RouteEndpoint(latitude=float(p.lat), longitude=float(p.lon)) for p in (a, b)]
    # The hour does not change the answer: neither provider applies a departure time.
    return resolve_route(RouteRequest(origin=ends[0], destination=ends[1], mode=mode, departure_at=datetime.now(timezone.utc)), db, use_cache=False)


def _road(result: RouteResult) -> Road:
    if result.status != "ok" or result.geometry is None:
        raise NoRoad(result.reason_code or "NO_ROUTE")
    return Road(distance_m=result.distance_m, duration_sec=result.duration_sec, coordinates=result.geometry.coordinates, credit=result.attribution or "")
