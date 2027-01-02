from datetime import date, datetime, timezone

import pytest

from agents.weather_agent import (
    score_weather,
    weather_warnings,
    run_weather_agent,
)
from core.schemas import Airport, TripRequest, WeatherReport
from providers.base import ProviderError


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


@pytest.fixture
def sample_destination():
    return Airport(
        iata="DEL",
        name="Indira Gandhi International Airport",
        city="Delhi",
        country_code="IN",
        latitude=28.5562,
        longitude=77.1000,
        timezone="Asia/Kolkata",
    )


def make_report(temp_max=31, rain=1.5, wind=12):
    return WeatherReport(
        kind="forecast",
        temp_min_c=22,
        temp_max_c=temp_max,
        rain_mm_per_day=rain,
        wind_kmh=wind,
        confidence="high",
        checked_at=datetime.now(timezone.utc),
    )


class FakeWeatherProvider:
    def __init__(self, report):
        self.report = report

    async def get_weather(self, airport, start, end):
        return self.report


class FailingWeatherProvider:
    async def get_weather(self, airport, start, end):
        raise ProviderError("Mock weather provider failure")


def test_mild_dry_weather_scores_100():
    assert score_weather(make_report()) == 96


def test_hot_rainy_weather_scores_low():
    report = make_report(temp_max=42, rain=30, wind=60)
    assert score_weather(report) == 0


def test_weather_warnings_are_generated():
    report = make_report(temp_max=40, rain=25, wind=55)
    warnings = weather_warnings(report)

    assert len(warnings) == 3
    assert any("rain" in w.lower() for w in warnings)
    assert any("temperature" in w.lower() for w in warnings)
    assert any("wind" in w.lower() for w in warnings)


def test_weather_warnings_use_strict_thresholds():
    report = make_report(temp_max=38, rain=20, wind=50)
    assert weather_warnings(report) == []


@pytest.mark.asyncio
async def test_weather_agent_returns_scored_report(
    sample_request,
    sample_destination,
):
    report = make_report()

    result = await run_weather_agent(
        FakeWeatherProvider(report),
        sample_destination,
        sample_request,
        "mock",
    )

    assert result.agent_name == "weather_agent"
    assert result.status == "success"
    assert len(result.results) == 1
    assert result.results[0].suitability_score == 96
    assert result.results[0].alerts == []
    assert result.summary == (
        "Weather: 22.0 to 31.0 C; rain 1.5 mm/day; score 96/100."
    )


@pytest.mark.asyncio
async def test_weather_agent_handles_provider_failure(
    sample_request,
    sample_destination,
):
    result = await run_weather_agent(
        FailingWeatherProvider(),
        sample_destination,
        sample_request,
        "mock",
    )

    assert result.agent_name == "weather_agent"
    assert result.status == "failed"
    assert result.results == []
    assert result.error is not None
    assert "Mock weather provider failure" in result.error


@pytest.mark.asyncio
async def test_weather_agent_preserves_provider_alerts(
    sample_request,
    sample_destination,
):
    report = make_report(temp_max=40, rain=25, wind=55)
    report.alerts = ["Provider alert"]

    result = await run_weather_agent(
        FakeWeatherProvider(report),
        sample_destination,
        sample_request,
        "mock",
    )

    assert result.status == "success"
    assert "Provider alert" in result.results[0].alerts
    assert len(result.warnings) == 3
    assert result.results[0].suitability_score == 0
