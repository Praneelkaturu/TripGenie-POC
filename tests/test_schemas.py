from datetime import date, datetime

import pytest
from pydantic import ValidationError

from core.schemas import (
    Airport, Preferences, CabinClass, OfferStatus, Label,
    TripRequest, FlightOffer, HotelOffer, WeatherReport,
    AgentEnvelope, ScoreBreakdown, Combination, Recommendation
)


NOW = datetime(2026, 12, 23, 10, 0, 0)


@pytest.fixture
def sample_trip():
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


@pytest.fixture
def sample_flight():
    return FlightOffer(
        offer_id="FL001",
        provider="mock",
        airlines=["IndiGo"],
        flight_numbers=["6E 201"],
        out_depart_at=NOW,
        out_arrive_at=datetime(2026, 12, 23, 12, 0),
        stops=0,
        total_minutes=120,
        price_inr=12000,
        checked_at=NOW,
    )


@pytest.fixture
def sample_hotel():
    return HotelOffer(
        offer_id="HT001",
        provider="mock",
        name="Sample Hotel",
        hotel_class=4,
        overall_rating=4.5,
        total_price_inr=20000,
        checked_at=NOW,
    )


@pytest.fixture
def sample_weather():
    return WeatherReport(
        kind="forecast",
        temp_min_c=22.0,
        temp_max_c=30.0,
        rain_mm_per_day=1.5,
        confidence="high",
        checked_at=NOW,
    )


def test_enums_build():
    assert CabinClass.ECONOMY.value == "economy"
    assert OfferStatus.AVAILABLE.value == "available"
    assert Label.BEST_OVERALL.value == "best_overall"


def test_airport_builds():
    airport = Airport(
        iata="HYD",
        name="Rajiv Gandhi International Airport",
        city="Hyderabad",
        country_code="IN",
        latitude=17.2403,
        longitude=78.4294,
        timezone="Asia/Kolkata",
    )
    assert airport.iata == "HYD"


def test_preferences_build():
    preferences = Preferences(
        direct_only=True,
        checked_bag=True,
        breakfast=True,
        min_stars=4,
    )
    assert preferences.direct_only is True


def test_trip_request_builds(sample_trip):
    assert sample_trip.origin_iata == "HYD"


def test_trip_request_nights(sample_trip):
    assert sample_trip.nights == 5


def test_flight_offer_builds(sample_flight):
    assert sample_flight.price_inr == 12000


def test_usd_flight_price_is_rejected(sample_flight):
    data = sample_flight.model_dump()
    data["currency"] = "USD"

    with pytest.raises(ValidationError):
        FlightOffer(**data)


def test_hotel_offer_builds(sample_hotel):
    assert sample_hotel.name == "Sample Hotel"


def test_weather_report_builds(sample_weather):
    assert sample_weather.kind == "forecast"


def test_agent_envelope_builds(sample_flight, sample_weather):
    envelope = AgentEnvelope(
        agent_name="flight_agent",
        status="success",
        search_timestamp=NOW,
        data_mode="mock",
        results=[sample_flight, sample_weather],
    )
    assert len(envelope.results) == 2


def test_score_breakdown_builds():
    scores = ScoreBreakdown(
        flight_value=90.0,
        hotel_value=85.0,
        flight_convenience=80.0,
        hotel_quality=88.0,
        overall=86.0,
    )
    assert scores.overall == 86.0


def test_combination_builds(sample_flight, sample_hotel):
    combination = Combination(
        flight=sample_flight,
        hotel=sample_hotel,
        total_inr=32000,
        within_budget=True,
    )
    assert combination.total_inr == 32000


def test_recommendation_builds(sample_flight, sample_hotel):
    combination = Combination(
        flight=sample_flight,
        hotel=sample_hotel,
        total_inr=32000,
        within_budget=True,
    )
    recommendation = Recommendation(
        combination=combination,
        label=Label.BEST_OVERALL,
        position=1,
        explanation="Best overall option",
    )
    assert recommendation.position == 1
