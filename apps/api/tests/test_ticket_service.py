"""Prices of trips made by the ticket service: only real ones are shown, for the whole group."""

import pytest
from geoalchemy2.elements import WKTElement

from app.core.config import settings
from app.models.entities import POI, Experience, Itinerary, Provider
from app.services.planner_service import PlannerService
from app.services.ticket_service import TicketService
from tests.conftest import add_slot


@pytest.fixture
def ticket(db_session, monkeypatch) -> dict:
    """A ticket for three people: two stops with a price, two whose experience has none."""
    monkeypatch.setattr(settings, "routing_provider", "mock")
    monkeypatch.setattr(settings, "real_data_only", False)
    provider = Provider(name="Demo provider", status="simulated")
    for category, basis, price in [
        ("cafe", "per_person", 0), ("tham-quan", "per_person", 100_000), ("an-uong", "per_group", 200_000), ("giai-tri", "per_person", 0),
    ]:
        poi = POI(name=f"Điểm {category}", description="Thử", district="District 1", latitude=10.775, longitude=106.7,
                  geom=WKTElement("POINT(106.7 10.775)", srid=4326), category=category, address="Địa chỉ thử", verification_status="simulated")
        experience = Experience(poi=poi, provider=provider, name=f"Trải nghiệm {category}", description="Thử", intent_tags=[],
                                duration_min=60, indoor=True, price_basis=basis, price_vnd=price, verification_status="simulated")
        db_session.add(experience)
        db_session.commit()
        add_slot(db_session, experience)
    return TicketService(db_session).generate_ticket("chat-1", "Khách thử", budget_vnd=900_000, group_size=3)


def test_a_new_ticket_shows_real_prices_for_the_group_and_no_invented_one(db_session, ticket):
    trip = PlannerService(db_session).get_itinerary(ticket["itinerary_id"])
    assert [(s["cost_basis"], s["cost_vnd"]) for s in trip["stops"]] == [
        ("unknown", None), ("listed", 300_000), ("listed", 200_000), ("unknown", None),
    ]
    assert (trip["estimated_cost_vnd"], trip["unknown_price_count"]) == (500_000, 2)
    assert (ticket["estimated_cost_vnd"], ticket["unknown_price_count"]) == (500_000, 2)


def test_an_old_ticket_whose_prices_cannot_be_trusted_shows_none(db_session, ticket):
    itinerary = db_session.get(Itinerary, ticket["itinerary_id"])
    for stop, per_person in zip(itinerary.stops, [65_000, 100_000, 150_000, 0]):
        stop.cost_basis, stop.cost_vnd = None, per_person
    itinerary.estimated_cost_vnd = 945_000
    db_session.commit()
    trip = PlannerService(db_session).get_itinerary(itinerary.id)
    assert {(s["cost_basis"], s["cost_vnd"]) for s in trip["stops"]} == {("unknown", None)}
    assert (trip["estimated_cost_vnd"], trip["unknown_price_count"]) == (0, 4)
