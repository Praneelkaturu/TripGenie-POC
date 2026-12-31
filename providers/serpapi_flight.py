import hashlib
from datetime import datetime, timezone
from typing import Optional

from core.schemas import FlightOffer, TripRequest
from providers.base import ProviderError
from providers.serpapi_client import SerpApiClient


class SerpApiFlightProvider:
    PROVIDER = "serpapi"
    TTL_MINUTES = 30
    MAX_RESULTS = 20

    TRAVEL_CLASSES = {
        "economy": 1,
        "premium_economy": 2,
        "business": 3,
        "first": 4,
    }

    def __init__(self, client: SerpApiClient):
        self.client = client

    @staticmethod
    def _validate_currency(data: dict) -> None:
        currency = data.get("search_parameters", {}).get("currency")
        if currency != "INR":
            raise ProviderError(
                f"SerpApi returned currency {currency!r}; only INR is supported."
            )

    @staticmethod
    def _itineraries(data: dict) -> list[dict]:
        return (
            data.get("best_flights", []) + data.get("other_flights", [])
        )[:SerpApiFlightProvider.MAX_RESULTS]

    @staticmethod
    def _parse_datetime(value: str) -> datetime:
        try:
            return datetime.fromisoformat(value)
        except (TypeError, ValueError) as exc:
            raise ProviderError("SerpApi returned an invalid flight date/time.") from exc

    @staticmethod
    def _baggage_note(item: dict) -> Optional[str]:
        extensions = item.get("extensions") or []
        for extension in extensions:
            if isinstance(extension, str) and "bag" in extension.lower():
                return extension
        return None

    @staticmethod
    def _offer_id(flight_numbers: list[str], departure_times: list[str]) -> str:
        identity = "|".join(flight_numbers + departure_times)
        return hashlib.sha1(identity.encode("utf-8")).hexdigest()[:16]

    def _parse_offer(self, item: dict) -> Optional[FlightOffer]:
        price = item.get("price")
        if price is None:
            return None

        legs = item.get("flights") or []
        if not legs:
            return None

        first_leg = legs[0]
        last_leg = legs[-1]

        first_departure = first_leg.get("departure_airport", {}).get("time")
        last_arrival = last_leg.get("arrival_airport", {}).get("time")

        if not first_departure or not last_arrival:
            return None

        flight_numbers = [
            leg["flight_number"]
            for leg in legs
            if leg.get("flight_number")
        ]
        airlines = list(dict.fromkeys(
            leg["airline"]
            for leg in legs
            if leg.get("airline")
        ))

        if not flight_numbers:
            return None

        layovers = item.get("layovers") or []
        departure_times = [
            leg.get("departure_airport", {}).get("time", "")
            for leg in legs
        ]

        try:
            return FlightOffer(
                offer_id=self._offer_id(flight_numbers, departure_times),
                provider=self.PROVIDER,
                airlines=airlines,
                flight_numbers=flight_numbers,
                out_depart_at=self._parse_datetime(first_departure),
                out_arrive_at=self._parse_datetime(last_arrival),
                stops=len(layovers),
                total_minutes=int(item["total_duration"]),
                overnight_layovers=sum(
                    1 for layover in layovers if layover.get("overnight") is True
                ),
                price_inr=int(price),
                currency="INR",
                baggage_note=self._baggage_note(item),
                booking_token=item.get("booking_token"),
                departure_token=item.get("departure_token"),
                checked_at=datetime.now(timezone.utc),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderError(
                "SerpApi returned an invalid flight itinerary."
            ) from exc

    async def _search(self, params: dict) -> dict:
        result = await self.client.search(
            params,
            trip_id=None,
            ttl_minutes=self.TTL_MINUTES,
        )
        self._validate_currency(result)
        return result

    async def search(self, req: TripRequest) -> list[FlightOffer]:
        travel_class = self.TRAVEL_CLASSES[req.cabin_class.value]

        params = {
            "engine": "google_flights",
            "departure_id": req.origin_iata,
            "arrival_id": req.destination_iata,
            "outbound_date": req.start_date.isoformat(),
            "return_date": req.end_date.isoformat(),
            "type": 1,
            "adults": req.adults,
            "travel_class": travel_class,
            "currency": "INR",
            "gl": "in",
            "hl": "en",
        }

        if req.preferences.direct_only:
            params["stops"] = 1

        result = await self._search(params)

        offers = []
        for item in self._itineraries(result):
            offer = self._parse_offer(item)
            if offer is not None:
                offers.append(offer)

        return offers

    async def get_return_leg(
        self,
        offer: FlightOffer,
        req: TripRequest,
    ) -> FlightOffer:
        if not offer.departure_token:
            raise ProviderError("Flight offer has no departure token.")

        params = {
            "engine": "google_flights",
            "departure_token": offer.departure_token,
            "departure_id": req.origin_iata,
            "arrival_id": req.destination_iata,
            "outbound_date": req.start_date.isoformat(),
            "return_date": req.end_date.isoformat(),
            "type": 1,
            "adults": req.adults,
            "travel_class": self.TRAVEL_CLASSES[req.cabin_class.value],
            "currency": "INR",
            "gl": "in",
            "hl": "en",
        }

        if req.preferences.direct_only:
            params["stops"] = 1

        result = await self._search(params)
        candidates = self._itineraries(result)

        if not candidates:
            raise ProviderError("SerpApi returned no return flight options.")

        return_item = candidates[0]
        legs = return_item.get("flights") or []
        if not legs:
            raise ProviderError("SerpApi return itinerary has no flight legs.")

        departure = legs[0].get("departure_airport", {}).get("time")
        arrival = legs[-1].get("arrival_airport", {}).get("time")

        if not departure or not arrival:
            raise ProviderError("SerpApi return itinerary has incomplete times.")

        return offer.model_copy(update={
            "ret_depart_at": self._parse_datetime(departure),
            "ret_arrive_at": self._parse_datetime(arrival),
            "booking_token": return_item.get("booking_token") or offer.booking_token,
        })

    async def get_booking_url(
        self,
        offer: FlightOffer,
        req: TripRequest,
    ) -> Optional[str]:
        if not offer.booking_token:
            return None

        params = {
            "engine": "google_flights",
            "booking_token": offer.booking_token,
            "currency": "INR",
            "gl": "in",
            "hl": "en",
        }

        result = await self._search(params)

        options = result.get("booking_options") or []

        for option in options:
            if not isinstance(option, dict):
                continue

            together = option.get("together") or {}
            booking_request = together.get("booking_request") or {}

            url = booking_request.get("url")
            if url:
                return url

        return None
