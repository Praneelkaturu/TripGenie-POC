import json
from datetime import date

import pytest

from core.schemas import Airport, HotelOffer, TripRequest
from providers.serpapi_hotel import SerpApiHotelProvider


@pytest.fixture
def sample_request():
    return TripRequest(
        origin_iata="HYD",
        destination_iata="BKK",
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
        iata="BKK",
        name="Suvarnabhumi Airport",
        city="Bangkok",
        country_code="TH",
        latitude=13.6900,
        longitude=100.7501,
        timezone="Asia/Bangkok",
    )


@pytest.fixture
def fixture_response():
    with open(
        "tests/fixtures/google_hotels.json",
        encoding="utf-8",
    ) as file:
        return json.load(file)


class FakeSerpApiClient:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def search(self, params, *, trip_id, ttl_minutes, no_cache=False):
        self.calls.append(params)
        return self.response


@pytest.mark.asyncio
async def test_search_parses_saved_fixture(
    sample_request,
    sample_destination,
    fixture_response,
):
    client = FakeSerpApiClient(fixture_response)
    provider = SerpApiHotelProvider(client)

    offers = await provider.search(sample_request, sample_destination)

    assert len(offers) == 2
    assert all(isinstance(offer, HotelOffer) for offer in offers)

    first = offers[0]
    assert first.name == "Grand Bangkok Hotel"
    assert first.provider == "serpapi"
    assert first.total_price_inr == 25000
    assert first.total_is_estimated is False
    assert first.hotel_class == 5
    assert first.overall_rating == 4.6
    assert first.reviews_count == 1250
    assert first.nearby == ["Central Bangkok", "BTS Station"]
    assert first.free_cancellation is True
    assert first.currency == "INR"


@pytest.mark.asyncio
async def test_nightly_rate_is_marked_estimated(
    sample_request,
    fixture_response,
):
    client = FakeSerpApiClient(fixture_response)
    provider = SerpApiHotelProvider(client)

    data = fixture_response["properties"][1]
    offer = provider._parse_property(data, sample_request)

    assert offer is not None
    assert offer.rate_per_night_inr == 2000
    assert offer.total_price_inr == 10000
    assert offer.total_is_estimated is True


@pytest.mark.asyncio
async def test_property_without_price_is_skipped(
    sample_request,
    fixture_response,
):
    provider = SerpApiHotelProvider(FakeSerpApiClient(fixture_response))

    data = fixture_response["properties"][2]

    assert provider._parse_property(data, sample_request) is None


@pytest.mark.asyncio
async def test_multiple_rooms_multiply_total_and_mark_estimated(
    sample_request,
    fixture_response,
):
    sample_request.rooms = 2
    provider = SerpApiHotelProvider(FakeSerpApiClient(fixture_response))

    offer = provider._parse_property(
        fixture_response["properties"][0],
        sample_request,
    )

    assert offer is not None
    assert offer.total_price_inr == 50000
    assert offer.total_is_estimated is True


@pytest.mark.asyncio
async def test_search_uses_google_hotels_parameters(
    sample_request,
    sample_destination,
    fixture_response,
):
    sample_request.preferences.min_stars = 4
    sample_request.preferences.free_cancellation = True

    client = FakeSerpApiClient(fixture_response)
    provider = SerpApiHotelProvider(client)

    await provider.search(sample_request, sample_destination)

    params = client.calls[0]

    assert params["engine"] == "google_hotels"
    assert params["q"] == "hotels in Bangkok"
    assert params["currency"] == "INR"
    assert params["gl"] == "in"
    assert params["hl"] == "en"
    assert params["hotel_class"] == "4"
    assert params["free_cancellation"] == "true"


@pytest.mark.asyncio
async def test_get_booking_url_returns_first_price_link(
    sample_request,
    fixture_response,
):
    client = FakeSerpApiClient(fixture_response)
    provider = SerpApiHotelProvider(client)

    offer = provider._parse_property(
        fixture_response["properties"][0],
        sample_request,
    )

    client.response = {"prices": fixture_response["properties"][0]["prices"]}
    url = await provider.get_booking_url(offer, sample_request)

    assert url == "https://example.com/hotel/001"
    assert client.calls[0]["property_token"] == "sample_property_token_001"


@pytest.mark.asyncio
async def test_get_booking_url_returns_none_without_property_token(
    sample_request,
):
    client = FakeSerpApiClient({})
    provider = SerpApiHotelProvider(client)

    offer = HotelOffer(
        offer_id="test",
        provider="serpapi",
        name="Test Hotel",
        total_price_inr=10000,
        checked_at=__import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ),
    )

    assert await provider.get_booking_url(offer, sample_request) is None
    assert client.calls == []
