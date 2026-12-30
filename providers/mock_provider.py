import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from pydantic import ValidationError

from core.schemas import (
    Airport,
    FlightOffer,
    HotelOffer,
    TripRequest,
    WeatherReport,
)
from providers.base import (
    ProviderError,
    WeatherProvider,
    FlightProvider,
    HotelProvider,
)


MOCK_DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "mock"


def load_mock_data(filename: str):
    file_path = MOCK_DATA_DIR / filename

    try:
        with file_path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        raise ProviderError(
            f"Could not load mock data: {filename}"
        ) from exc


def build_models(
    data: list,
    model,
    checked_at: datetime | None = None,
    stale_offer_id: str | None = None,
    warnings: Optional[list[str]] = None,
) -> list:
    """Convert JSON records into validated Pydantic model objects."""
    results = []

    for item in data:
        try:
            item = dict(item)

            if checked_at is not None and "checked_at" in item:
                item["checked_at"] = checked_at

                if item.get("offer_id") == stale_offer_id:
                    item["checked_at"] = checked_at - timedelta(hours=2)

            results.append(model(**item))

        except ValidationError as exc:
            if warnings is not None:
                offer_id = item.get("offer_id", "Unknown offer")

                reasons = "; ".join(
                    f'{error["msg"]} (received: {error.get("input")})'
                    for error in exc.errors()
                )

                warnings.append(
                    f"{offer_id} was dropped: {reasons}"
                )

    return results


class MockWeatherProvider(WeatherProvider):

    def __init__(self):
        self.data = load_mock_data("weather.json")

    async def get_weather(
        self,
        airport: Airport,
        start,
        end,
    ) -> WeatherReport:
        try:
            return WeatherReport(**self.data)
        except ValidationError as exc:
            raise ProviderError(
                "Invalid mock weather data"
            ) from exc


class MockFlightProvider(FlightProvider):

    def __init__(self, fail: bool = False):
        self.fail = fail
        self.data = load_mock_data("flights.json")
        self.warnings: list[str] = []

    async def search(
        self,
        req: TripRequest,
    ) -> list[FlightOffer]:

        if self.fail:
            raise ProviderError(
                "Mock flight provider failure"
            )

        self.warnings.clear()
        now = datetime.now(timezone.utc)

        return build_models(
            self.data,
            FlightOffer,
            checked_at=now,
            stale_offer_id="FL014",
            warnings=self.warnings,
        )

    async def get_return_leg(
        self,
        offer: FlightOffer,
        req: TripRequest,
    ) -> FlightOffer:
        return offer

    async def get_booking_url(
        self,
        offer: FlightOffer,
        req: TripRequest,
    ) -> Optional[str]:
        return offer.booking_url


class MockHotelProvider(HotelProvider):

    def __init__(self):
        self.data = load_mock_data("hotels.json")
        self.warnings: list[str] = []

    async def search(
        self,
        req: TripRequest,
        destination: Airport,
    ) -> list[HotelOffer]:
        self.warnings.clear()
        now = datetime.now(timezone.utc)

        return build_models(
            self.data,
            HotelOffer,
            checked_at=now,
            warnings=self.warnings,
        )

    async def get_booking_url(
        self,
        offer: HotelOffer,
        req: TripRequest,
    ) -> Optional[str]:
        return offer.booking_url
