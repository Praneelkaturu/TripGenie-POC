import re
from datetime import datetime, timezone

from agents.templates import flight_summary
from core.schemas import AgentEnvelope, FlightOffer, TripRequest
from utils.logger import redact
from providers.base import FlightProvider, ProviderError


def _safe_error(message: str) -> str:
    """Remove credentials from provider error messages."""
    return re.sub(
        r"(?i)(api[_ -]?key|token|secret|password)\s*[:=]\s*\S+",
        r"\1=[REDACTED]",
        message,
    )


async def run_flight_agent(
    provider: FlightProvider,
    req: TripRequest,
    data_mode: str,
) -> AgentEnvelope:
    warnings: list[str] = []
    offers_dropped = False

    try:
        offers = await provider.search(req)

        # Preserve provider warnings, including rejected USD sample offers.
        provider_warnings = getattr(provider, "warnings", [])
        warnings.extend(provider_warnings)

        if provider_warnings:
            offers_dropped = True

        valid_offers: list[FlightOffer] = []

        for offer in offers:
            if offer.currency != "INR":
                warnings.append(
                    f"{offer.offer_id} was dropped because its currency "
                    f"is {offer.currency}; only INR offers are supported."
                )
                offers_dropped = True
                continue

            if offer.baggage_note is None:
                warnings.append(
                    f"{offer.offer_id} has unknown baggage information."
                )

            valid_offers.append(offer)

        status = "partial" if offers_dropped else "success"

        summaries = [flight_summary(offer) for offer in valid_offers]
        summary = (
            " ".join(summaries)
            if summaries
            else "No valid INR flight offers were found."
        )

        return AgentEnvelope(
            agent_name="flight_agent",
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
            agent_name="flight_agent",
            status="failed",
            search_timestamp=datetime.now(timezone.utc),
            data_mode=data_mode,
            results=[],
            summary="Flight search failed.",
            warnings=warnings,
            error=_safe_error(redact(str(exc))),
        )
