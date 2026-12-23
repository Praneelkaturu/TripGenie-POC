from datetime import date, datetime, timedelta

import pytest

from core.schemas import FlightOffer, HotelOffer, TripRequest
from engine.combination_engine import make_pairs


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


def make_flight(offer_id, price):
    now = datetime(2027, 1, 1, 10, 0)

    return FlightOffer(
        offer_id=offer_id,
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


def make_hotel(offer_id, price):
    return HotelOffer(
        offer_id=offer_id,
        provider="mock",
        name="Test Hotel",
        total_price_inr=price,
        checked_at=datetime(2027, 1, 1, 10, 0),
    )


def test_ten_flights_and_ten_hotels_create_100_pairs():
    flights = [make_flight(f"FL{i:03}", 20000) for i in range(10)]
    hotels = [make_hotel(f"HT{i:03}", 15000) for i in range(10)]

    pairs = make_pairs(flights, hotels, make_request())

    assert len(pairs) == 100


def test_eleven_flights_raise_value_error():
    flights = [make_flight(f"FL{i:03}", 20000) for i in range(11)]
    hotels = [make_hotel("HT001", 15000)]

    with pytest.raises(ValueError):
        make_pairs(flights, hotels, make_request())


def test_eleven_hotels_raise_value_error():
    flights = [make_flight("FL001", 20000)]
    hotels = [make_hotel(f"HT{i:03}", 15000) for i in range(11)]

    with pytest.raises(ValueError):
        make_pairs(flights, hotels, make_request())


def test_total_inr_is_flight_plus_hotel():
    flight = make_flight("FL001", 20000)
    hotel = make_hotel("HT001", 15000)

    pairs = make_pairs([flight], [hotel], make_request())

    assert pairs[0].total_inr == 35000


def test_pair_uses_t21_budget_check():
    flight = make_flight("FL001", 20000)
    hotel = make_hotel("HT001", 26000)

    pairs = make_pairs([flight], [hotel], make_request())

    assert pairs[0].within_budget is False
    assert pairs[0].over_budget_inr == 1000


def test_pair_respects_total_limit():
    flight = make_flight("FL001", 20000)
    hotel = make_hotel("HT001", 15000)

    pairs = make_pairs(
        [flight],
        [hotel],
        make_request(total_limit_inr=34000),
    )

    assert pairs[0].within_budget is False
    assert pairs[0].over_budget_inr == 1000
