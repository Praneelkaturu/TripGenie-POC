from datetime import datetime, timedelta, timezone
from typing import Callable, TypeVar

from core.schemas import FlightOffer, HotelOffer, TripRequest, OfferStatus


T = TypeVar("T")


def mark_freshness(offers: list, now: datetime, fresh_minutes: int) -> list:
    """Mark available offers older than the freshness limit as stale."""
    freshness_limit = timedelta(minutes=fresh_minutes)

    for offer in offers:
        checked_at = offer.checked_at

        if checked_at.tzinfo is None:
            checked_at = checked_at.replace(tzinfo=timezone.utc)

        age = now - checked_at

        if (
            age > freshness_limit
            and offer.status == OfferStatus.AVAILABLE
        ):
            offer.status = OfferStatus.STALE

    return offers


def _price(offer):
    """Get the INR price from either a flight or hotel offer."""
    price = getattr(offer, "price_inr", None)

    if price is None:
        price = getattr(offer, "total_price_inr", None)

    return price


def _drop_reason(offer) -> str | None:
    """Return the reason an offer should be dropped, if any."""
    status = getattr(offer, "status", None)
    status_value = getattr(status, "value", status)

    if status_value == OfferStatus.UNAVAILABLE.value:
        return "offer is unavailable"

    if getattr(offer, "currency", None) != "INR":
        return "offer currency is not INR"

    price = _price(offer)

    if price is None or price <= 0:
        return "offer has no valid price"

    return None


def filter_flights(
    offers: list[FlightOffer],
    req: TripRequest,
) -> tuple[list[FlightOffer], list[str]]:
    """Filter invalid and excessively expensive flight offers."""
    kept = []
    warnings = []

    maximum_price = req.flight_budget_inr * 1.10

    for offer in offers:
        reason = _drop_reason(offer)

        if reason is not None:
            warnings.append(
                f"Flight {getattr(offer, 'offer_id', 'unknown')} dropped: {reason}"
            )
            continue

        if offer.price_inr > maximum_price:
            warnings.append(
                f"Flight {offer.offer_id} dropped: price exceeds 110% of flight budget"
            )
            continue

        kept.append(offer)

    return kept, warnings


def filter_hotels(
    offers: list[HotelOffer],
    req: TripRequest,
) -> tuple[list[HotelOffer], list[str]]:
    """Filter invalid and excessively expensive hotel offers."""
    kept = []
    warnings = []

    maximum_price = req.hotel_budget_inr * 1.10

    for offer in offers:
        reason = _drop_reason(offer)

        if reason is not None:
            warnings.append(
                f"Hotel {getattr(offer, 'offer_id', 'unknown')} dropped: {reason}"
            )
            continue

        if offer.total_price_inr > maximum_price:
            warnings.append(
                f"Hotel {offer.offer_id} dropped: price exceeds 110% of hotel budget"
            )
            continue

        kept.append(offer)

    return kept, warnings


def keep_top(
    offers: list[T],
    key: Callable[[T], float],
    n: int = 10,
) -> list[T]:
    """Keep the highest-scoring offers; cheaper offers win score ties."""

    def sort_key(offer):
        price = _price(offer)

        if price is None:
            price = float("inf")

        return (-key(offer), price)

    return sorted(offers, key=sort_key)[:max(0, min(n, 10))]

