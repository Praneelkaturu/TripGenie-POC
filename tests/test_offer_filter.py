from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from core.schemas import FlightOffer, HotelOffer, OfferStatus, TripRequest
from engine.offer_filter import (
    mark_freshness,
    filter_flights,
    filter_hotels,
    keep_top,
)


@pytest.fixture
def sample_request():
    return TripRequest(
        origin_iata="HYD",
        destination_iata="DEL",
        start_date=date(2027, 3, 10),
        end_date=date(2027, 3, 15),
        adults=2,
        rooms=1,
        flight_budget_inr=30000,
        hotel_budget_inr=25000,
    )


def make_flight(
    offer_id="FL001",
    price=25000,
    currency="INR",
    status=OfferStatus.AVAILABLE,
    checked_at=None,
):
    return SimpleNamespace(
        offer_id=offer_id,
        price_inr=price,
        currency=currency,
        status=status,
        checked_at=checked_at or datetime.now(timezone.utc),
    )


def make_hotel(
    offer_id="HT001",
    price=20000,
    currency="INR",
    status=OfferStatus.AVAILABLE,
):
    return SimpleNamespace(
        offer_id=offer_id,
        total_price_inr=price,
        currency=currency,
        status=status,
    )


def test_31_minute_old_flight_is_marked_stale():
    now = datetime.now(timezone.utc)
    flight = make_flight(
        checked_at=now - timedelta(minutes=31)
    )

    result = mark_freshness([flight], now, 30)

    assert result[0].status == OfferStatus.STALE


def test_recent_flight_remains_available():
    now = datetime.now(timezone.utc)
    flight = make_flight(
        checked_at=now - timedelta(minutes=10)
    )

    result = mark_freshness([flight], now, 30)

    assert result[0].status == OfferStatus.AVAILABLE


def test_filter_flights_drops_invalid_and_expensive_offers(sample_request):
    offers = [
        make_flight("FL001", 25000),
        make_flight("FL002", 34000),
        make_flight("FL003", 25000, status=OfferStatus.UNAVAILABLE),
        make_flight("FL004", 25000, currency="USD"),
        make_flight("FL005", None),
        make_flight("FL006", 33000),
    ]

    kept, warnings = filter_flights(offers, sample_request)

    assert [offer.offer_id for offer in kept] == ["FL001", "FL006"]
    assert len(warnings) == 4


def test_filter_hotels_drops_invalid_and_expensive_offers(sample_request):
    offers = [
        make_hotel("HT001", 20000),
        make_hotel("HT002", 28000),
        make_hotel("HT003", 20000, status=OfferStatus.UNAVAILABLE),
        make_hotel("HT004", 20000, currency="USD"),
        make_hotel("HT005", None),
        make_hotel("HT006", 27500),
    ]

    kept, warnings = filter_hotels(offers, sample_request)

    assert [offer.offer_id for offer in kept] == ["HT001", "HT006"]
    assert len(warnings) == 4


def test_keep_top_never_returns_more_than_10():
    offers = [
        make_flight(f"FL{i:03}", 20000 + i)
        for i in range(15)
    ]

    result = keep_top(offers, key=lambda offer: 100)

    assert len(result) == 10


def test_keep_top_uses_cheaper_offer_when_scores_tie():
    expensive = make_flight("FL001", 28000)
    cheaper = make_flight("FL002", 25000)

    result = keep_top(
        [expensive, cheaper],
        key=lambda offer: 90,
    )

    assert result[0].offer_id == "FL002"


def test_keep_top_orders_by_highest_score_first():
    offers = [
        make_flight("FL001", 20000),
        make_flight("FL002", 22000),
        make_flight("FL003", 18000),
    ]

    scores = {
        "FL001": 70,
        "FL002": 95,
        "FL003": 80,
    }

    result = keep_top(
        offers,
        key=lambda offer: scores[offer.offer_id],
    )

    assert [offer.offer_id for offer in result] == [
        "FL002",
        "FL003",
        "FL001",
    ]


def test_naive_timestamp_is_treated_as_utc():
    now = datetime.now(timezone.utc)
    flight = make_flight(
        checked_at=(now - timedelta(minutes=31)).replace(tzinfo=None)
    )

    result = mark_freshness([flight], now, 30)

    assert result[0].status == OfferStatus.STALE


def test_old_unavailable_flight_remains_unavailable(sample_request):
    now = datetime.now(timezone.utc)
    flight = make_flight(
        status=OfferStatus.UNAVAILABLE,
        checked_at=now - timedelta(hours=2),
    )

    mark_freshness([flight], now, 30)
    kept, warnings = filter_flights([flight], sample_request)

    assert flight.status == OfferStatus.UNAVAILABLE
    assert kept == []
    assert any("offer is unavailable" in warning for warning in warnings)

