from datetime import date, datetime, timedelta

from core.schemas import FlightOffer, HotelOffer, TripRequest
from engine.budget_engine import (
    flight_within_budget,
    hotel_within_budget,
    check_pair,
)


def make_request(total_limit_inr=None):
    return TripRequest(
        origin_iata="HYD",
        destination_iata="DEL",
        start_date=date(2027, 3, 10),
        end_date=date(2027, 3, 15),
        adults=1,
        flight_budget_inr=30000,
        hotel_budget_inr=25000,
        total_limit_inr=total_limit_inr,
    )


def make_flight(price):
    now = datetime(2027, 1, 1, 10, 0)
    return FlightOffer(
        offer_id="FL001",
        provider="mock",
        airlines=["Test Airlines"],
        flight_numbers=["TA101"],
        out_depart_at=now,
        out_arrive_at=now + timedelta(hours=2),
        stops=0,
        total_minutes=120,
        price_inr=price,
        checked_at=now,
    )


def make_hotel(price):
    return HotelOffer(
        offer_id="HT001",
        provider="mock",
        name="Test Hotel",
        total_price_inr=price,
        checked_at=datetime(2027, 1, 1, 10, 0),
    )


def test_exactly_on_budget_passes():
    req = make_request()
    flight = make_flight(30000)
    hotel = make_hotel(25000)

    assert flight_within_budget(flight, req) is True
    assert hotel_within_budget(hotel, req) is True
    assert check_pair(flight, hotel, req) == (True, 0)


def test_one_rupee_over_budget_fails():
    req = make_request()

    flight = make_flight(30001)
    hotel = make_hotel(25000)
    assert flight_within_budget(flight, req) is False
    assert check_pair(flight, hotel, req) == (False, 1)

    flight = make_flight(30000)
    hotel = make_hotel(25001)
    assert hotel_within_budget(hotel, req) is False
    assert check_pair(flight, hotel, req) == (False, 1)


def test_cheap_flight_cannot_compensate_for_expensive_hotel():
    req = make_request()
    flight = make_flight(10000)
    hotel = make_hotel(26000)

    assert check_pair(flight, hotel, req) == (False, 1000)


def test_total_limit_applies_only_when_set():
    flight = make_flight(20000)
    hotel = make_hotel(15000)

    req_without_limit = make_request()
    assert check_pair(flight, hotel, req_without_limit) == (True, 0)

    req_with_limit = make_request(total_limit_inr=34000)
    assert check_pair(flight, hotel, req_with_limit) == (False, 1000)
