from datetime import date, datetime, timedelta

import pytest
from rich.console import Console

import cli.display as display
from core.schemas import (
    Combination,
    FlightOffer,
    HotelOffer,
    Label,
    OfferStatus,
    Recommendation,
    TripRequest,
    WeatherReport,
)


NOW = datetime(2026, 12, 30, 19, 0, 0)


@pytest.fixture
def recording_console(monkeypatch):
    test_console = Console(record=True, force_terminal=False, width=120)
    monkeypatch.setattr(display, "console", test_console)
    return test_console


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
def sample_recommendation():
    flight = FlightOffer(
        offer_id="FL001",
        provider="mock",
        airlines=["IndiGo"],
        flight_numbers=["6E 201"],
        out_depart_at=NOW,
        out_arrive_at=NOW + timedelta(hours=2),
        stops=0,
        total_minutes=120,
        price_inr=28200,
        checked_at=NOW,
    )
    hotel = HotelOffer(
        offer_id="HT001",
        provider="mock",
        name="Sample Hotel",
        hotel_class=4,
        overall_rating=4.5,
        total_price_inr=20000,
        checked_at=NOW,
    )
    combination = Combination(
        flight=flight,
        hotel=hotel,
        total_inr=48200,
        within_budget=True,
    )
    return Recommendation(
        combination=combination,
        label=Label.BEST_OVERALL,
        position=1,
        explanation="Best overall option",
    )


def test_show_banner_displays_sample_data(recording_console):
    display.show_banner("mock", 10)
    output = recording_console.export_text()
    assert "SAMPLE DATA" in output
    assert "10" in output


def test_show_trip_summary_displays_inr(recording_console, sample_trip):
    display.show_trip_summary(sample_trip)
    output = recording_console.export_text()
    assert "INR 30,000" in output
    assert "HYD" in output
    assert "DEL" in output


def test_show_weather_displays_climate_disclaimer(recording_console):
    weather = WeatherReport(
        kind="climate_estimate",
        temp_min_c=22.0,
        temp_max_c=30.0,
        rain_mm_per_day=1.5,
        confidence="medium",
        checked_at=NOW,
    )
    display.show_weather(weather, [])
    assert "Estimate from past years, not a forecast" in recording_console.export_text()


def test_show_recommendations_displays_price_and_check_time(
    recording_console, sample_recommendation
):
    display.show_recommendations([sample_recommendation], NOW)
    output = recording_console.export_text()
    assert "INR 48,200" in output
    assert "30-12-2026 19:00:00" in output


def test_show_recommendations_warns_when_stale(
    recording_console, sample_recommendation
):
    sample_recommendation.combination.flight.status = OfferStatus.STALE
    display.show_recommendations([sample_recommendation], NOW)
    assert "Price may have changed" in recording_console.export_text()


def test_show_explanation_stream(recording_console):
    display.show_explanation_stream(["Best ", "overall ", "choice."])
    assert "Best overall choice." in recording_console.export_text()


def test_show_warnings(recording_console):
    display.show_warnings(["Weather data unavailable"])
    assert "Weather data unavailable" in recording_console.export_text()


def test_show_history_displays_inr(recording_console):
    display.show_history([
        {
            "date": "30-12-2026",
            "route": "HYD-DEL",
            "status": "completed",
            "total_inr": 48200,
        }
    ])
    output = recording_console.export_text()
    assert "HYD-DEL" in output
    assert "INR 48,200" in output


def test_show_usage(recording_console):
    display.show_usage(25, 250)
    output = recording_console.export_text()
    assert "25/250" in output
    assert "Remaining: 225" in output


def test_progress_is_a_context_manager(recording_console):
    with display.progress(["Searching flights", "Searching hotels"]):
        pass
