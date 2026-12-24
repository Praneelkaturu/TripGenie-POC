from datetime import date, datetime, timedelta, timezone

import pytest

from core.schemas import (
    Airport,
    FlightOffer,
    HotelOffer,
    TripRequest,
    WeatherReport,
)
from providers.base import ProviderError
from engine.offer_filter import mark_freshness
from providers.mock_provider import (
    MockWeatherProvider,
    MockFlightProvider,
    MockHotelProvider,
)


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
def sample_airport():
    return Airport(
        iata="DEL",
        name="Indira Gandhi International Airport",
        city="Delhi",
        country_code="IN",
        latitude=28.5562,
        longitude=77.1000,
        timezone="Asia/Kolkata",
    )


@pytest.mark.asyncio
async def test_mock_weather_provider_returns_valid_report(
    sample_airport,
    sample_request,
):
    provider = MockWeatherProvider()

    result = await provider.get_weather(
        sample_airport,
        sample_request.start_date,
        sample_request.end_date,
    )

    assert isinstance(result, WeatherReport)
    assert result.source == "mock"


@pytest.mark.asyncio
async def test_mock_flight_provider_returns_valid_inr_offers(
    sample_request,
):
    provider = MockFlightProvider()

    offers = await provider.search(sample_request)

    assert len(offers) == 14
    assert all(isinstance(offer, FlightOffer) for offer in offers)
    assert all(offer.provider == "mock" for offer in offers)
    assert all(offer.currency == "INR" for offer in offers)

    assert "FL015" not in [offer.offer_id for offer in offers]

    assert any(
        "FL015" in warning and "USD" in warning
        for warning in provider.warnings
    )


@pytest.mark.asyncio
async def test_mock_flight_provider_raises_error_when_configured_to_fail(
    sample_request,
):
    provider = MockFlightProvider(fail=True)

    with pytest.raises(ProviderError):
        await provider.search(sample_request)


@pytest.mark.asyncio
async def test_mock_hotel_provider_returns_valid_offers(
    sample_request,
    sample_airport,
):
    provider = MockHotelProvider()

    offers = await provider.search(sample_request, sample_airport)

    assert len(offers) == 15
    assert all(isinstance(offer, HotelOffer) for offer in offers)
    assert all(offer.provider == "mock" for offer in offers)
    assert all(offer.currency == "INR" for offer in offers)


@pytest.mark.asyncio
async def test_mock_hotel_provider_includes_special_cases(
    sample_request,
    sample_airport,
):
    provider = MockHotelProvider()

    offers = await provider.search(sample_request, sample_airport)

    estimated_offers = [
        offer for offer in offers if offer.total_is_estimated
    ]
    missing_rating_offers = [
        offer for offer in offers if offer.overall_rating is None
    ]
    over_budget_offers = [
        offer
        for offer in offers
        if offer.total_price_inr > sample_request.hotel_budget_inr
    ]

    assert len(estimated_offers) == 1
    assert len(missing_rating_offers) == 2
    assert len(over_budget_offers) == 3


@pytest.mark.asyncio
async def test_mock_flight_provider_uses_current_utc_freshness(sample_request):
    provider = MockFlightProvider()
    now = datetime.now(timezone.utc)

    offers = await provider.search(sample_request)
    mark_freshness(offers, now, 30)

    stale_offer = next(offer for offer in offers if offer.offer_id == "FL014")
    fresh_offers = [offer for offer in offers if offer.offer_id != "FL014"]

    assert stale_offer.status.value == "stale"
    assert all(offer.checked_at.tzinfo is not None for offer in offers)
    assert all(offer.status.value == "available" for offer in fresh_offers)
    assert all(
        abs((now - offer.checked_at).total_seconds()) < 60
        for offer in fresh_offers
    )


@pytest.mark.asyncio
async def test_mock_hotel_provider_uses_current_utc_timestamps(
    sample_request,
    sample_airport,
):
    provider = MockHotelProvider()
    now = datetime.now(timezone.utc)

    offers = await provider.search(sample_request, sample_airport)
    mark_freshness(offers, now, 30)

    assert len(offers) == 15
    assert all(offer.checked_at.tzinfo is not None for offer in offers)
    assert all(offer.status.value == "available" for offer in offers)
    assert all(
        abs((now - offer.checked_at).total_seconds()) < 60
        for offer in offers
    )
