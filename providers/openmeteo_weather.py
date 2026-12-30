import json
import sqlite3
from datetime import date, datetime, timedelta, timezone

import httpx

from core.schemas import Airport, WeatherReport
from providers.base import ProviderError, WeatherProvider


FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

FORECAST_TTL = timedelta(hours=6)
ARCHIVE_TTL = timedelta(days=30)


class OpenMeteoWeatherProvider(WeatherProvider):
    def __init__(self, http: httpx.AsyncClient, conn: sqlite3.Connection):
        self.http = http
        self.conn = conn

    async def get_weather(
        self,
        airport: Airport,
        start: date,
        end: date,
    ) -> WeatherReport:
        if end < start:
            raise ProviderError("Trip end date cannot be before start date")

        today = datetime.now(timezone.utc).date()
        days_until_start = (start - today).days

        if 0 <= days_until_start <= 16:
            return await self._get_forecast(airport, start, end)

        return await self._get_climate_estimate(airport, start, end)

    def _cache_get(self, key: str):
        now = datetime.now(timezone.utc).isoformat()
        row = self.conn.execute(
            """
            SELECT response
            FROM api_cache
            WHERE cache_key = ? AND expires_at > ?
            """,
            (key, now),
        ).fetchone()

        if row is None:
            return None

        try:
            return json.loads(row["response"])
        except (TypeError, json.JSONDecodeError):
            return None

    def _cache_put(self, key: str, data: dict, ttl: timedelta) -> None:
        now = datetime.now(timezone.utc)
        self.conn.execute(
            """
            INSERT INTO api_cache
                (cache_key, response, expires_at, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                response = excluded.response,
                expires_at = excluded.expires_at,
                created_at = excluded.created_at
            """,
            (
                key,
                json.dumps(data),
                (now + ttl).isoformat(),
                now.isoformat(),
            ),
        )
        self.conn.commit()

    async def _request(self, url: str, params: dict, key: str, ttl: timedelta):
        cached = self._cache_get(key)
        if cached is not None:
            return cached

        try:
            response = await self.http.get(url, params=params)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError("Open-Meteo request failed") from exc

        if not isinstance(data, dict) or "daily" not in data:
            raise ProviderError("Open-Meteo returned an invalid daily response")

        self._cache_put(key, data, ttl)
        return data

    async def _get_forecast(
        self,
        airport: Airport,
        start: date,
        end: date,
    ) -> WeatherReport:
        params = {
            "latitude": airport.latitude,
            "longitude": airport.longitude,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": ",".join([
                "temperature_2m_max",
                "temperature_2m_min",
                "precipitation_sum",
                "precipitation_probability_max",
                "wind_speed_10m_max",
            ]),
            "hourly": "relative_humidity_2m",
            "timezone": "UTC",
        }

        key = (
            f"openmeteo:forecast:{airport.latitude}:{airport.longitude}:"
            f"{start.isoformat()}:{end.isoformat()}"
        )
        data = await self._request(
            FORECAST_URL, params, key, FORECAST_TTL
        )

        confidence = (
            "high"
            if (start - datetime.now(timezone.utc).date()).days <= 7
            else "medium"
        )
        return self._build_report(data, start, end, "forecast", confidence)

    async def _get_climate_estimate(
        self,
        airport: Airport,
        start: date,
        end: date,
    ) -> WeatherReport:
        today = datetime.now(timezone.utc).date()
        archive_start = today.replace(year=today.year - 10)
        archive_end = today - timedelta(days=1)

        params = {
            "latitude": airport.latitude,
            "longitude": airport.longitude,
            "start_date": archive_start.isoformat(),
            "end_date": archive_end.isoformat(),
            "daily": ",".join([
                "temperature_2m_max",
                "temperature_2m_min",
                "precipitation_sum",
                "wind_speed_10m_max",
                "relative_humidity_2m_mean",
            ]),
            "timezone": "UTC",
        }

        key = (
            f"openmeteo:archive:{airport.latitude}:{airport.longitude}:"
            f"{archive_start.isoformat()}:{archive_end.isoformat()}:"
            f"{start.month}-{start.day}:{end.month}-{end.day}"
        )
        data = await self._request(
            ARCHIVE_URL, params, key, ARCHIVE_TTL
        )

        return self._build_report(
            data, start, end, "climate_estimate", "low"
        )

    def _build_report(
        self,
        data: dict,
        start: date,
        end: date,
        kind: str,
        confidence: str,
    ) -> WeatherReport:
        daily = data.get("daily", {})
        dates = daily.get("time", [])

        selected_indices = []
        for index, value in enumerate(dates):
            try:
                day = date.fromisoformat(value)
            except (TypeError, ValueError):
                continue

            if kind == "forecast":
                if start <= day <= end:
                    selected_indices.append(index)
            else:
                trip_month_days = set()
                current = start
                while current <= end:
                    trip_month_days.add((current.month, current.day))
                    current += timedelta(days=1)

                if (day.month, day.day) in trip_month_days:
                    selected_indices.append(index)

        if not selected_indices:
            raise ProviderError("Open-Meteo returned no matching daily weather data")

        def average(field: str, required: bool = True):
            values = daily.get(field)
            if values is None:
                if required:
                    raise ProviderError(f"Open-Meteo response is missing {field}")
                return None

            selected = [
                values[i]
                for i in selected_indices
                if i < len(values) and values[i] is not None
            ]
            if not selected:
                if required:
                    raise ProviderError(f"No usable values for {field}")
                return None

            return sum(selected) / len(selected)

        def average_hourly_humidity():
            hourly = data.get("hourly", {})
            times = hourly.get("time", [])
            values = hourly.get("relative_humidity_2m", [])

            selected = []
            for timestamp, value in zip(times, values):
                try:
                    day = datetime.fromisoformat(timestamp).date()
                except (TypeError, ValueError):
                    continue

                if start <= day <= end and value is not None:
                    selected.append(value)

            if not selected:
                return None

            return sum(selected) / len(selected)

        humidity = (
            average_hourly_humidity()
            if kind == "forecast"
            else average("relative_humidity_2m_mean", required=False)
        )

        return WeatherReport(
            kind=kind,
            temp_min_c=average("temperature_2m_min"),
            temp_max_c=average("temperature_2m_max"),
            rain_mm_per_day=average("precipitation_sum"),
            rain_probability_pct=average(
                "precipitation_probability_max", required=False
            ),
            humidity_pct=humidity,
            wind_kmh=average("wind_speed_10m_max", required=False),
            alerts=[],
            suitability_score=0,
            confidence=confidence,
            advice_text="",
            source="open-meteo",
            checked_at=datetime.now(timezone.utc),
        )
