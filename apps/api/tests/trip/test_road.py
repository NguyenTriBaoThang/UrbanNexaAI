from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.adapters.routing.provider import NoRouteFound, RouteEstimate, RoutingProviderError
from app.api.routes import trips as routes
from app.core.config import settings
from app.models.trip_entities import TripPlace
from app.services import routing_service


class Roads:
    """Goong with one-way streets: the way back is longer or shorter, by direction."""

    def __init__(self, metres):
        self.metres, self.calls = metres, []

    def get_route(self, origin, destination, mode, **_):
        self.calls.append((origin, destination, mode))
        metres = self.metres["there" if origin[0] < destination[0] else "back"]
        if isinstance(metres, Exception):
            raise metres
        return RouteEstimate(provider="goong_directions_v2", distance_m=metres, duration_min=5, duration_sec=300, attribution="Goong Directions",
                             geometry=[origin, (origin[0], destination[1]), destination])


@pytest.fixture
def pair(db_session):
    db_session.add_all([TripPlace(ext_id=n, destination="tp-hcm", name=n, kind="an-uong", lat=lat, lon=106.70, price=0) for n, lat in (("A", 10.77), ("B", 10.78))])
    db_session.commit()
    return db_session.scalars(select(TripPlace.id).order_by(TripPlace.lat)).all()


@pytest.fixture
def goong(monkeypatch):
    def use(there=2300, back=900):
        roads = Roads({"there": there, "back": back})
        monkeypatch.setattr(routing_service, "make_routing_provider", lambda db=None: roads)
        monkeypatch.setattr(routing_service, "walking_provider", lambda: None)
        return roads
    return use


def get(client, pair, mode="motorcycle"):
    return client.get("/api/trips/road", params={"origin": pair[0], "destination": pair[1], "mode": mode})


def test_a_guest_gets_the_real_road_and_it_is_paid_for_once(client, pair, goong):
    roads = goong()
    first, second = get(client, pair), get(client, pair)
    assert first.status_code == 200, first.text
    assert first.json() == second.json()
    assert (first.json()["distance_m"], first.json()["duration_sec"], first.json()["by_vehicle"]) == (2300, 300, False)
    assert first.json()["coordinates"] == [[106.70, 10.77], [106.70, 10.77], [106.70, 10.78]] and len(roads.calls) == 1
    assert "max-age=86400" in first.headers["cache-control"]


def test_a_walk_takes_the_shorter_direction_at_walking_pace_and_says_so(client, pair, goong):
    goong(there=2300, back=900)
    walk = get(client, pair, "walking").json()
    assert (walk["distance_m"], walk["duration_sec"], walk["by_vehicle"]) == (900, 720, True)
    assert walk["coordinates"][0] == [106.70, 10.77] and walk["coordinates"][-1] == [106.70, 10.78]


def test_a_walk_survives_one_direction_without_a_road(client, pair, goong):
    goong(there=NoRouteFound("none"), back=900)
    assert get(client, pair, "walking").json()["distance_m"] == 900


@pytest.mark.parametrize(("failure", "status", "code"), [
    (NoRouteFound("none"), 404, "NO_ROUTE"), (RoutingProviderError("later", code="ROUTING_QUOTA_EXCEEDED"), 503, "ROUTING_QUOTA_EXCEEDED")])
def test_no_road_is_an_error_and_never_a_straight_line(client, pair, goong, failure, status, code):
    goong(there=failure, back=failure)
    answer = get(client, pair)
    assert answer.status_code == status and code in answer.text and "distance_m" not in answer.text


def test_unknown_places_are_not_looked_up(client, pair, goong):
    roads = goong()
    assert get(client, [pair[0], 99999]).status_code == 404 and roads.calls == []


def test_guests_have_a_daily_limit_on_paid_lookups_only(client, pair, goong, monkeypatch):
    goong()
    counted = []
    monkeypatch.setattr(routes, "settings", SimpleNamespace(rate_limit_enabled=True, rate_limit_prefix="t", trusted_proxy_ips=settings.trusted_proxy_ips))
    monkeypatch.setattr(routes, "check_rate_limit", lambda key, limit, window: (counted.append(key), (len(counted) <= 1, 0))[1])
    assert get(client, pair).status_code == 200 and get(client, pair).status_code == 200 and len(counted) == 1
    assert get(client, pair, "car").status_code == 429
