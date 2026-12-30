import json
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

import providers.openmeteo_weather as weather_module
from core.schemas import Airport, WeatherReport
from providers.openmeteo_weather import OpenMeteoWeatherProvider


FIXTURES = Path(__file__).parent / "fixtures"


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


class FakeHTTPClient:
    def __init__(self, data):
        self.data = data
        self.calls = []

    async def get(self, url, params):
        self.calls.append((url, params))
        return FakeResponse(self.data)


class FixedDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 20, tzinfo=tz)


@pytest.fixture
def airport():
    return Airport(
        iata="MAA",
        name="Chennai International Airport",
        city="Chennai",
        country_code="IN",
        latitude=13.0827,
        longitude=80.2707,
        timezone="Asia/Kolkata",
    )


@pytest.fixture
def database():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE api_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cache_key TEXT NOT NULL UNIQUE,
            response TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    yield conn
    conn.close()


@pytest.mark.asyncio
async def test_forecast_parsing_and_aggregation(
    monkeypatch, airport, database
):
    monkeypatch.setattr(weather_module, "datetime", FixedDateTime)

    data = json.loads(
        (FIXTURES / "openmeteo_forecast.json").read_text()
    )
    client = FakeHTTPClient(data)
    provider = OpenMeteoWeatherProvider(client, database)

    result = await provider.get_weather(
        airport,
        date(2026, 12, 28),
        date(2026, 12, 30),
    )

    assert isinstance(result, WeatherReport)
    assert result.kind == "forecast"
    assert result.confidence == "medium"
    assert result.temp_min_c == pytest.approx(22.1667, rel=1e-3)
    assert result.temp_max_c == pytest.approx(30.3333, rel=1e-3)
    assert result.rain_mm_per_day == pytest.approx(1.3333, rel=1e-3)
    assert result.rain_probability_pct == pytest.approx(20)
    assert result.humidity_pct == pytest.approx(65)
    assert result.wind_kmh == pytest.approx(12)
    assert result.suitability_score == 0
    assert len(client.calls) == 1
    assert client.calls[0][0] == weather_module.FORECAST_URL


@pytest.mark.asyncio
async def test_archive_parsing_and_averaging(
    monkeypatch, airport, database
):
    monkeypatch.setattr(weather_module, "datetime", FixedDateTime)

    data = json.loads(
        (FIXTURES / "openmeteo_archive.json").read_text()
    )
    client = FakeHTTPClient(data)
    provider = OpenMeteoWeatherProvider(client, database)

    result = await provider.get_weather(
        airport,
        date(2027, 12, 28),
        date(2027, 12, 30),
    )

    assert isinstance(result, WeatherReport)
    assert result.kind == "climate_estimate"
    assert result.confidence == "low"
    assert result.temp_min_c == pytest.approx(21.033333, rel=1e-5)
    assert result.temp_max_c == pytest.approx(30.033333, rel=1e-5)
    assert result.rain_mm_per_day == pytest.approx(0.933333, rel=1e-5)
    assert result.suitability_score == 0
    assert len(client.calls) == 1
    assert client.calls[0][0] == weather_module.ARCHIVE_URL



@pytest.mark.asyncio
async def test_forecast_uses_six_hour_cache(
    monkeypatch, airport, database
):
    monkeypatch.setattr(weather_module, "datetime", FixedDateTime)

    data = json.loads(
        (FIXTURES / "openmeteo_forecast.json").read_text()
    )
    client = FakeHTTPClient(data)
    provider = OpenMeteoWeatherProvider(client, database)

    await provider.get_weather(
        airport, date(2026, 12, 28), date(2026, 12, 30)
    )
    await provider.get_weather(
        airport, date(2026, 12, 28), date(2026, 12, 30)
    )

    assert len(client.calls) == 1

    row = database.execute(
        "SELECT expires_at FROM api_cache"
    ).fetchone()

    expiry = datetime.fromisoformat(row["expires_at"])
    assert expiry == datetime(2026, 12, 20, 6, tzinfo=timezone.utc)


@pytest.mark.asyncio
async def test_archive_uses_thirty_day_cache(
    monkeypatch, airport, database
):
    monkeypatch.setattr(weather_module, "datetime", FixedDateTime)

    data = json.loads(
        (FIXTURES / "openmeteo_archive.json").read_text()
    )
    client = FakeHTTPClient(data)
    provider = OpenMeteoWeatherProvider(client, database)

    await provider.get_weather(
        airport, date(2027, 12, 28), date(2027, 12, 30)
    )
    await provider.get_weather(
        airport, date(2027, 12, 28), date(2027, 12, 30)
    )

    assert len(client.calls) == 1

    row = database.execute(
        "SELECT expires_at FROM api_cache"
    ).fetchone()

    expiry = datetime.fromisoformat(row["expires_at"])
    assert expiry == datetime(2027, 1, 19, tzinfo=timezone.utc)
@pytest.mark.asyncio
async def test_expired_forecast_cache_calls_api_again(
    monkeypatch, airport, database
):
    monkeypatch.setattr(weather_module, "datetime", FixedDateTime)

    data = json.loads(
        (FIXTURES / "openmeteo_forecast.json").read_text()
    )
    client = FakeHTTPClient(data)
    provider = OpenMeteoWeatherProvider(client, database)

    await provider.get_weather(
        airport, date(2026, 12, 28), date(2026, 12, 30)
    )

    database.execute(
        "UPDATE api_cache SET expires_at = ?",
        ("2026-12-19T23:59:59+00:00",),
    )
    database.commit()

    await provider.get_weather(
        airport, date(2026, 12, 28), date(2026, 12, 30)
    )

    assert len(client.calls) == 2
