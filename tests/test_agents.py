from datetime import date

import pytest

from agents.flight_agent import run_flight_agent
from agents.hotel_agent import run_hotel_agent
from core.schemas import Airport, TripRequest
from providers.base import ProviderError
from providers.mock_provider import MockFlightProvider, MockHotelProvider


@pytest.fixture
def sample_request():
    return TripRequest(
        origin_iata="HYD",
        destination_iata="DEL",
        start_date=date(2027, 3, 10),
        end_date=date(2027, 3, 15),
        adults=2,
        rooms=1,
        flight_budget_inr=30000,
        hotel_budget_inr=25000,
    )


@pytest.fixture
def sample_destination():
    return Airport(
        iata="DEL",
        name="Indira Gandhi International Airport",
        city="Delhi",
        country_code="IN",
        latitude=28.5562,
        longitude=77.1000,
        timezone="Asia/Kolkata",
    )


class FailingHotelProvider:
    async def search(self, req, destination):
        raise ProviderError("Mock hotel provider failure")

    async def get_booking_url(self, offer, req):
        return None


@pytest.mark.asyncio
async def test_flight_agent_returns_inr_offers_and_usd_warning(sample_request):
    provider = MockFlightProvider()

    result = await run_flight_agent(provider, sample_request, "mock")

    assert result.agent_name == "flight_agent"
    assert result.status == "partial"
    assert len(result.results) > 0
    assert all(offer.currency == "INR" for offer in result.results)
    assert any(
        "FL015" in warning and "USD" in warning
        for warning in result.warnings
    )


@pytest.mark.asyncio
async def test_flight_agent_handles_provider_failure(sample_request):
    provider = MockFlightProvider(fail=True)

    result = await run_flight_agent(provider, sample_request, "mock")

    assert result.status == "failed"
    assert result.results == []
    assert result.error is not None


@pytest.mark.asyncio
async def test_hotel_agent_returns_results_and_unknown_value_warnings(
    sample_request,
    sample_destination,
):
    provider = MockHotelProvider()

    result = await run_hotel_agent(
        provider,
        sample_request,
        sample_destination,
        "mock",
    )

    assert result.agent_name == "hotel_agent"
    assert result.status == "success"
    assert len(result.results) > 0
    assert all(offer.currency == "INR" for offer in result.results)
    assert any("unknown" in warning.lower() for warning in result.warnings)


@pytest.mark.asyncio
async def test_hotel_agent_handles_provider_failure(
    sample_request,
    sample_destination,
):
    provider = FailingHotelProvider()

    result = await run_hotel_agent(
        provider,
        sample_request,
        sample_destination,
        "mock",
    )

    assert result.status == "failed"
    assert result.results == []
    assert result.error is not None
    assert "Mock hotel provider failure" in result.error


class SecretFailingFlightProvider:
    async def search(self, req):
        raise ProviderError("Provider failed: api_key=TEST_SECRET_123")

    async def get_return_leg(self, offer, req):
        return offer

    async def get_booking_url(self, offer, req):
        return None


class SecretFailingHotelProvider:
    async def search(self, req, destination):
        raise ProviderError("Provider failed: api_key=TEST_SECRET_456")

    async def get_booking_url(self, offer, req):
        return None


@pytest.mark.asyncio
async def test_flight_agent_redacts_api_key(sample_request):
    result = await run_flight_agent(
        SecretFailingFlightProvider(),
        sample_request,
        "mock",
    )

    assert result.status == "failed"
    assert "TEST_SECRET_123" not in result.error
    assert "[REDACTED]" in result.error


@pytest.mark.asyncio
async def test_hotel_agent_redacts_api_key(sample_request, sample_destination):
    result = await run_hotel_agent(
        SecretFailingHotelProvider(),
        sample_request,
        sample_destination,
        "mock",
    )

    assert result.status == "failed"
    assert "TEST_SECRET_456" not in result.error
    assert "[REDACTED]" in result.error

class UnknownHotelValuesProvider:
    def __init__(self, hotel):
        self.hotel = hotel

    async def search(self, req, destination):
        return [self.hotel]

    async def get_booking_url(self, offer, req):
        return None


@pytest.mark.asyncio
async def test_hotel_agent_warns_for_unknown_location_and_cancellation(
    sample_request,
    sample_destination,
):
    from datetime import datetime, timezone
    from core.schemas import HotelOffer

    hotel = HotelOffer(
        offer_id="HT900",
        provider="mock",
        name="Lake View",
        hotel_class=4,
        overall_rating=4.2,
        location_rating=None,
        free_cancellation=None,
        taxes_included="yes",
        total_price_inr=18000,
        checked_at=datetime.now(timezone.utc),
    )

    result = await run_hotel_agent(
        UnknownHotelValuesProvider(hotel),
        sample_request,
        sample_destination,
        "mock",
    )

    assert result.status == "success"
    assert any(
        "location rating" in warning.lower()
        for warning in result.warnings
    )
    assert any(
        "free cancellation" in warning.lower()
        for warning in result.warnings
    )
