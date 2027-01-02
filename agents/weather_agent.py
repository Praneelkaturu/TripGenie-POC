import re
from datetime import datetime, timezone

from agents.templates import weather_summary
from core.schemas import AgentEnvelope, Airport, TripRequest, WeatherReport
from providers.base import WeatherProvider


def score_weather(r: WeatherReport) -> int:
    score = 100

    if r.temp_max_c > 32:
        score -= 5 * (r.temp_max_c - 32)

    if r.temp_max_c < 15:
        score -= 4 * (15 - r.temp_max_c)

    score -= min(40, 3 * r.rain_mm_per_day)

    if r.wind_kmh is not None and r.wind_kmh > 30:
        score -= r.wind_kmh - 30

    return max(0, min(100, round(score)))


def weather_warnings(r: WeatherReport) -> list[str]:
    warnings = []

    if r.rain_mm_per_day > 20:
        warnings.append(
            f"Heavy rain expected: {r.rain_mm_per_day} mm per day."
        )

    if r.temp_max_c > 38:
        warnings.append(
            f"High maximum temperature: {r.temp_max_c} °C."
        )

    if r.wind_kmh is not None and r.wind_kmh > 50:
        warnings.append(
            f"Strong winds expected: {r.wind_kmh} km/h."
        )

    return warnings


def _safe_error(message: str) -> str:
    return re.sub(
        r"(?i)(api[_ -]?key|token|secret|password)\s*[:=]\s*\S+",
        r"\1=[REDACTED]",
        message,
    )


async def run_weather_agent(
    provider: WeatherProvider,
    destination: Airport,
    req: TripRequest,
    data_mode: str,
) -> AgentEnvelope:
    try:
        report = await provider.get_weather(
            destination,
            req.start_date,
            req.end_date,
        )

        report.suitability_score = score_weather(report)
        warnings = weather_warnings(report)

        report.alerts = list(dict.fromkeys(report.alerts + warnings))

        return AgentEnvelope(
            agent_name="weather_agent",
            status="success",
            search_timestamp=report.checked_at,
            data_mode=data_mode,
            results=[report],
            summary=weather_summary(report),
            warnings=warnings,
        )

    except Exception as exc:
        return AgentEnvelope(
            agent_name="weather_agent",
            status="failed",
            search_timestamp=datetime.now(timezone.utc),
            data_mode=data_mode,
            results=[],
            summary="Weather search failed.",
            error=_safe_error(str(exc)),
        )
