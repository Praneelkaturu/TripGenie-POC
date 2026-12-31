import json
from datetime import date
from pathlib import Path

import pytest

from core.schemas import FlightOffer, TripRequest
from providers.base import ProviderError
from providers.serpapi_flight import SerpApiFlightProvider


FIXTURES = Path(__file__).parent / "fixtures"


class FakeSerpApiClient:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def search(self, params, *, trip_id, ttl_minutes, no_cache=False):
        self.calls.append(params)
        return self.response


def load_fixture(name):
    path = FIXTURES / name
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def sample_request():
    return TripRequest(
        origin_iata="HYD",
        destination_iata="BKK",
        start_date=date(2027, 1, 15),
        end_date=date(2027, 1, 20),
        adults=1,
        flight_budget_inr=40000,
        hotel_budget_inr=20000,
    )


@pytest.mark.asyncio
async def test_search_parses_real_google_flights_fixture(sample_request):
    response = load_fixture("google_flights_hyd_bkk.json")
    client = FakeSerpApiClient(response)
    provider = SerpApiFlightProvider(client)

    offers = await provider.search(sample_request)

    assert offers
    assert all(isinstance(offer, FlightOffer) for offer in offers)
    assert all(offer.currency == "INR" for offer in offers)
    assert all(offer.provider == "serpapi" for offer in offers)
    assert all(offer.price_inr > 0 for offer in offers)

    thai = next(
        offer for offer in offers
        if "TG 358" in offer.flight_numbers
    )
    assert thai.out_depart_at.isoformat() == "2027-01-15T16:35:00"
    assert thai.out_arrive_at.isoformat() == "2027-01-15T21:35:00"
    assert thai.stops == 0
    assert thai.total_minutes == 210
    assert thai.departure_token

    assert len(client.calls) == 1
    assert client.calls[0]["engine"] == "google_flights"
    assert client.calls[0]["currency"] == "INR"


@pytest.mark.asyncio
async def test_get_return_leg_parses_real_return_fixture(sample_request):
    outbound_data = load_fixture("google_flights_hyd_bkk.json")
    return_data = load_fixture("google_flights_hyd_bkk_return.json")

    outbound_client = FakeSerpApiClient(outbound_data)
    provider = SerpApiFlightProvider(outbound_client)
    offers = await provider.search(sample_request)

    offer = next(
        item for item in offers
        if "TG 358" in item.flight_numbers
    )

    return_client = FakeSerpApiClient(return_data)
    return_provider = SerpApiFlightProvider(return_client)

    updated = await return_provider.get_return_leg(offer, sample_request)

    assert updated.ret_depart_at.isoformat() == "2027-01-20T13:15:00"
    assert updated.ret_arrive_at.isoformat() == "2027-01-20T15:20:00"
    assert updated.booking_token


@pytest.mark.asyncio
async def test_usd_response_is_rejected(sample_request):
    response = load_fixture("google_flights_hyd_bkk.json")
    response["search_parameters"]["currency"] = "USD"

    provider = SerpApiFlightProvider(FakeSerpApiClient(response))

    with pytest.raises(ProviderError, match="only INR"):
        await provider.search(sample_request)


def test_itinerary_without_price_is_skipped():
    provider = SerpApiFlightProvider(FakeSerpApiClient({}))

    item = {
        "flights": [
            {
                "airline": "Test Air",
                "flight_number": "TA 100",
                "departure_airport": {"time": "2027-01-15 10:00"},
                "arrival_airport": {"time": "2027-01-15 12:00"},
            }
        ],
        "total_duration": 120,
    }

    assert provider._parse_offer(item) is None


@pytest.mark.asyncio
async def test_search_skips_itinerary_without_price(sample_request):
    response = load_fixture("google_flights_hyd_bkk.json")
    response["best_flights"].insert(0, {
        "flights": [
            {
                "airline": "Test Air",
                "flight_number": "TA 100",
                "departure_airport": {"time": "2027-01-15 10:00"},
                "arrival_airport": {"time": "2027-01-15 12:00"},
            }
        ],
        "total_duration": 120,
    })

    provider = SerpApiFlightProvider(FakeSerpApiClient(response))
    offers = await provider.search(sample_request)

    assert len(offers) == 9
    assert all("TA 100" not in offer.flight_numbers for offer in offers)
