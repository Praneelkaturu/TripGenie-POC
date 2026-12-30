
from datetime import datetime

from agents.templates import (
    weather_summary,
    flight_summary,
    hotel_summary,
    pair_explanation,
)
from core.schemas import (
    FlightOffer,
    HotelOffer,
    WeatherReport,
    Combination,
    Recommendation,
    Label,
)


NOW = datetime(2026, 12, 23, 10, 0, 0)


def sample_flight(**overrides):
    data = {
        "offer_id": "FL001",
        "provider": "mock",
        "airlines": ["IndiGo"],
        "flight_numbers": ["6E 201"],
        "out_depart_at": NOW,
        "out_arrive_at": datetime(2026, 12, 23, 12, 0),
        "stops": 0,
        "total_minutes": 120,
        "price_inr": 12000,
        "checked_at": NOW,
    }
    data.update(overrides)
    return FlightOffer(**data)


def sample_hotel(**overrides):
    data = {
        "offer_id": "HT001",
        "provider": "mock",
        "name": "Sample Hotel",
        "hotel_class": 4,
        "overall_rating": 4.5,
        "total_price_inr": 20000,
        "checked_at": NOW,
    }
    data.update(overrides)
    return HotelOffer(**data)


def sample_weather(**overrides):
    data = {
        "kind": "forecast",
        "temp_min_c": 22.0,
        "temp_max_c": 30.0,
        "rain_mm_per_day": 1.5,
        "confidence": "high",
        "checked_at": NOW,
    }
    data.update(overrides)
    return WeatherReport(**data)


def test_weather_summary():
    result = weather_summary(sample_weather())
    assert "22.0" in result
    assert "30.0" in result
    assert "1.5" in result


def test_flight_summary_formats_inr():
    result = flight_summary(sample_flight())
    assert "INR 12,000" in result
    assert "IndiGo" in result


def test_flight_summary_unknown_baggage():
    result = flight_summary(sample_flight(baggage_note=None))
    assert "unknown" in result
    assert "None" not in result


def test_hotel_summary_formats_inr():
    result = hotel_summary(sample_hotel())
    assert "INR 20,000" in result
    assert "Sample Hotel" in result


def test_hotel_summary_unknown_values():
    result = hotel_summary(
        sample_hotel(
            hotel_class=None,
            overall_rating=None,
        )
    )
    assert "unknown" in result
    assert "None" not in result


def test_pair_explanation_formats_inr():
    flight = sample_flight()
    hotel = sample_hotel()

    combination = Combination(
        flight=flight,
        hotel=hotel,
        total_inr=32000,
        within_budget=True,
    )

    recommendation = Recommendation(
        combination=combination,
        label=Label.BEST_OVERALL,
        position=1,
        explanation="Best overall option",
    )

    result = pair_explanation(recommendation)

    assert "INR 32,000" in result
    assert "Best Overall" in result
    assert "None" not in result


def test_hotel_summary_marks_an_estimated_total():
    result = hotel_summary(
        sample_hotel(total_price_inr=14000, total_is_estimated=True)
    )
    assert "INR 14,000 estimated total" in result


def test_hotel_summary_says_whether_breakfast_is_included():
    assert "breakfast: yes" in hotel_summary(
        sample_hotel(breakfast_included=True)
    )
    assert "breakfast: no" in hotel_summary(
        sample_hotel(breakfast_included=False)
    )
    assert "breakfast: unknown" in hotel_summary(
        sample_hotel(breakfast_included=None)
    )
