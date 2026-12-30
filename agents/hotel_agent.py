from datetime import datetime, timezone
import re

from agents.templates import hotel_summary
from core.schemas import AgentEnvelope, Airport, HotelOffer, TripRequest
from utils.logger import redact
from providers.base import HotelProvider, ProviderError


def _safe_error(message: str) -> str:
    """Remove credentials from provider error messages."""
    return re.sub(
        r"(?i)(api[_ -]?key|token|secret|password)\s*[:=]\s*\S+",
        r"\1=[REDACTED]",
        message,
    )


async def run_hotel_agent(
    provider: HotelProvider,
    req: TripRequest,
    destination: Airport,
    data_mode: str,
) -> AgentEnvelope:
    warnings: list[str] = []
    offers_dropped = False

    try:
        offers = await provider.search(req, destination)

        provider_warnings = getattr(provider, "warnings", [])
        warnings.extend(provider_warnings)

        if provider_warnings:
            offers_dropped = True

        valid_offers: list[HotelOffer] = []

        for offer in offers:
            if offer.currency != "INR":
                warnings.append(
                    f"{offer.offer_id} was dropped because its currency "
                    f"is {offer.currency}; only INR offers are supported."
                )
                offers_dropped = True
                continue

            if offer.hotel_class is None:
                warnings.append(
                    f"{offer.offer_id} has unknown hotel star class."
                )

            if offer.overall_rating is None:
                warnings.append(
                    f"{offer.offer_id} has unknown hotel rating."
                )

            if offer.location_rating is None:
                warnings.append(
                    f"{offer.offer_id} has unknown location rating."
                )

            if offer.free_cancellation is None:
                warnings.append(
                    f"{offer.offer_id} has unknown free cancellation; "
                    f"treated as not free."
                )

            if offer.taxes_included == "unknown":
                warnings.append(
                    f"{offer.offer_id} has unknown tax information."
                )

            valid_offers.append(offer)

        status = "partial" if offers_dropped else "success"
        summaries = [hotel_summary(offer) for offer in valid_offers]

        summary = (
            " ".join(summaries)
            if summaries
            else "No valid INR hotel offers were found."
        )

        return AgentEnvelope(
            agent_name="hotel_agent",
            status=status,
            search_timestamp=(
                valid_offers[0].checked_at
                if valid_offers
                else datetime.now(timezone.utc)
            ),
            data_mode=data_mode,
            results=valid_offers,
            summary=summary,
            warnings=warnings,
        )

    except ProviderError as exc:
        return AgentEnvelope(
            agent_name="hotel_agent",
            status="failed",
            search_timestamp=datetime.now(timezone.utc),
            data_mode=data_mode,
            results=[],
            summary="Hotel search failed.",
            warnings=warnings,
            error=_safe_error(redact(str(exc))),
        )
