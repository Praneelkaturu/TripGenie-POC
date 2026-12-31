import hashlib
from datetime import datetime, timezone
from typing import Optional

from core.schemas import Airport, HotelOffer, TripRequest
from providers.base import HotelProvider, ProviderError
from providers.serpapi_client import SerpApiClient


class SerpApiHotelProvider(HotelProvider):
    def __init__(self, client: SerpApiClient):
        self.client = client

    async def search(
        self,
        req: TripRequest,
        destination: Airport,
    ) -> list[HotelOffer]:

        params = {
            "engine": "google_hotels",
            "q": f"hotels in {destination.city}",
            "check_in_date": req.start_date.isoformat(),
            "check_out_date": req.end_date.isoformat(),
            "adults": req.adults,
            "currency": "INR",
            "gl": "in",
            "hl": "en",
        }

        if req.preferences.min_stars is not None:
            params["hotel_class"] = str(req.preferences.min_stars)

        if req.preferences.free_cancellation:
            params["free_cancellation"] = "true"

        response = await self.client.search(
            params,
            trip_id=None,
            ttl_minutes=60,
        )

        properties = response.get("properties", [])
        offers = []

        for property_data in properties[:20]:
            offer = self._parse_property(property_data, req)

            if offer is not None:
                offers.append(offer)

        return offers

    def _parse_property(
        self,
        data: dict,
        req: TripRequest,
    ) -> Optional[HotelOffer]:

        property_token = data.get("property_token")

        total_rate = data.get("total_rate") or {}
        nightly_rate = data.get("rate_per_night") or {}

        total_value = total_rate.get("extracted_lowest")
        nightly_value = nightly_rate.get("extracted_lowest")

        estimated = False

        if total_value is not None:
            total_price = int(total_value)
        elif nightly_value is not None and req.nights > 0:
            total_price = int(nightly_value) * req.nights
            estimated = True
        else:
            return None

        if req.rooms > 1:
            total_price *= req.rooms
            estimated = True

        rate_per_night = (
            int(nightly_value)
            if nightly_value is not None
            else None
        )

        prices = data.get("prices") or []
        first_price = prices[0] if prices else {}

        cancellation = first_price.get("free_cancellation")
        if cancellation is None:
            cancellation = first_price.get("cancellation")

        if isinstance(cancellation, str):
            cancellation = cancellation.strip().lower() in {
                "true",
                "yes",
                "free cancellation",
            }

        hotel_class = data.get("hotel_class")
        if isinstance(hotel_class, str):
            digits = "".join(
                character
                for character in hotel_class
                if character.isdigit()
            )
            hotel_class = int(digits) if digits else None

        nearby = [
            place["name"]
            for place in data.get("nearby_places", [])
            if isinstance(place, dict) and place.get("name")
        ]

        amenities = data.get("amenities") or []
        if not isinstance(amenities, list):
            amenities = []

        reviews = data.get("reviews")
        if reviews is not None:
            reviews = int(reviews)

        rating = data.get("overall_rating")
        location_rating = data.get("location_rating")

        offer_id = hashlib.sha1(
            str(property_token).encode("utf-8")
        ).hexdigest()[:16]

        return HotelOffer(
            offer_id=offer_id,
            provider="serpapi",
            property_token=property_token,
            name=data.get("name") or "Unknown hotel",
            hotel_class=hotel_class,
            overall_rating=rating,
            reviews_count=reviews,
            rating_source="google" if rating is not None else None,
            location_rating=location_rating,
            latitude=data.get("gps_coordinates", {}).get("latitude"),
            longitude=data.get("gps_coordinates", {}).get("longitude"),
            amenities=amenities,
            nearby=nearby,
            free_cancellation=cancellation,
            rate_per_night_inr=rate_per_night,
            total_price_inr=total_price,
            total_is_estimated=estimated,
            taxes_included="unknown",
            currency="INR",
            price_source=first_price.get("source"),
            checked_at=datetime.now(timezone.utc),
        )

    async def get_booking_url(
        self,
        offer: HotelOffer,
        req: TripRequest,
    ) -> Optional[str]:

        if not offer.property_token:
            return None

        params = {
            "engine": "google_hotels",
            "property_token": offer.property_token,
            "check_in_date": req.start_date.isoformat(),
            "check_out_date": req.end_date.isoformat(),
            "adults": req.adults,
            "currency": "INR",
            "gl": "in",
            "hl": "en",
        }

        response = await self.client.search(
            params,
            trip_id=None,
            ttl_minutes=60,
        )

        prices = response.get("prices") or []

        for price in prices:
            link = price.get("link")
            if link:
                return link

        return None
