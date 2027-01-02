from datetime import date

import pytest

from core.schemas import TripRequest
from cli import input_handler


class FakeAirport:
    def __init__(self, iata, city, name):
        self.iata = iata
        self.city = city
        self.name = name


def fake_airport_lookup(iata):
    airports = {
        "HYD": FakeAirport("HYD", "Hyderabad", "Rajiv Gandhi International"),
        "BKK": FakeAirport("BKK", "Bangkok", "Suvarnabhumi"),
    }
    return airports.get(iata)


def fake_find_airports(value):
    airport = fake_airport_lookup(value.strip().upper())
    return [airport] if airport else []


def valid_raw():
    return {
        "origin_iata": "HYD",
        "destination_iata": "BKK",
        "start_date": "10-02-2027",
        "end_date": "15-02-2027",
        "adults": 2,
        "rooms": 1,
        "flight_budget_inr": 30000,
        "hotel_budget_inr": 20000,
    }


def fake_validate_trip(raw, today):
    from datetime import datetime

    errors = []

    try:
        start = datetime.strptime(raw["start_date"], "%d-%m-%Y").date()
        end = datetime.strptime(raw["end_date"], "%d-%m-%Y").date()
    except (ValueError, TypeError, KeyError):
        return None, ["Start date must use DD-MM-YYYY format."]

    if start < today:
        errors.append("Start date cannot be before today.")

    if end <= start:
        errors.append("End date must be after start date.")

    if not raw.get("adults"):
        errors.append("Adults must be between 1 and 9.")

    if not raw.get("flight_budget_inr"):
        errors.append("Flight budget must be above 0.")

    if not raw.get("hotel_budget_inr"):
        errors.append("Hotel budget must be above 0.")

    if errors:
        return None, errors

    return TripRequest(
        origin_iata=raw["origin_iata"],
        destination_iata=raw["destination_iata"],
        start_date=start,
        end_date=end,
        adults=int(raw["adults"]),
        rooms=int(raw.get("rooms", 1)),
        flight_budget_inr=int(raw["flight_budget_inr"]),
        hotel_budget_inr=int(raw["hotel_budget_inr"]),
        total_limit_inr=raw.get("total_limit_inr"),
        cabin_class=raw.get("cabin_class", "economy"),
        preferences=raw.get("preferences", {}),
    ), []


def setup_mocks(monkeypatch):
    monkeypatch.setattr(input_handler, "get_airport", fake_airport_lookup)
    monkeypatch.setattr(input_handler, "find_airports", fake_find_airports)
    monkeypatch.setattr(input_handler, "validate_trip", fake_validate_trip)


def test_wrong_date_is_asked_again(monkeypatch):
    setup_mocks(monkeypatch)

    answers = iter(["12-02-2027"])
    prompts = []

    def fake_input(prompt):
        prompts.append(prompt)
        return next(answers)

    monkeypatch.setattr("builtins.input", fake_input)

    raw = valid_raw()
    raw["start_date"] = "01-01-2026"

    result = input_handler.complete_missing(raw, date(2027, 1, 2))

    assert result.start_date == date(2027, 2, 12)
    assert len(prompts) == 1
    assert "Departure date" in prompts[0]


@pytest.mark.asyncio
async def test_ai_missing_budget_asks_only_for_budget(monkeypatch):
    setup_mocks(monkeypatch)

    prompts = []

    def fake_input(prompt):
        prompts.append(prompt)
        return "30000"

    monkeypatch.setattr("builtins.input", fake_input)

    class FakeLLM:
        async def generate_json(self, **kwargs):
            return input_handler.TripInputFields(
                origin_iata="HYD",
                destination_iata="BKK",
                start_date="10-02-2027",
                end_date="15-02-2027",
                adults=2,
                rooms=1,
                hotel_budget_inr=20000,
            )

    parsed = await input_handler.parse_plain_request(
        "Hyderabad to Bangkok for two adults",
        FakeLLM(),
    )

    result = input_handler.complete_missing(parsed, date(2027, 1, 2))

    assert result.flight_budget_inr == 30000
    assert len(prompts) == 1
    assert "Flight budget" in prompts[0]
