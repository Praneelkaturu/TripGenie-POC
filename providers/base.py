
from datetime import date
from typing import Optional, Protocol

from core.schemas import (
    Airport,
    FlightOffer,
    HotelOffer,
    TripRequest,
    WeatherReport,
)


class ProviderError(Exception):
    """Raised when a provider request fails."""


class QuotaExceeded(ProviderError):
    """Raised when a provider's request quota is exhausted."""


class WeatherProvider(Protocol):
    async def get_weather(
        self,
        airport: Airport,
        start: date,
        end: date,
    ) -> WeatherReport:
        ...


class FlightProvider(Protocol):
    async def search(self, req: TripRequest) -> list[FlightOffer]:
        ...

    async def get_return_leg(
        self,
        offer: FlightOffer,
        req: TripRequest,
    ) -> FlightOffer:
        ...

    async def get_booking_url(
        self,
        offer: FlightOffer,
        req: TripRequest,
    ) -> Optional[str]:
        ...


class HotelProvider(Protocol):
    async def search(
        self,
        req: TripRequest,
        destination: Airport,
    ) -> list[HotelOffer]:
        ...

    async def get_booking_url(
        self,
        offer: HotelOffer,
        req: TripRequest,
    ) -> Optional[str]:
        ...
