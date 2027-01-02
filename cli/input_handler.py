from __future__ import annotations

from datetime import date
from typing import Optional, TYPE_CHECKING

from pydantic import BaseModel, Field

from core.schemas import TripRequest

if TYPE_CHECKING:
    from core.llm_client import LLMClient


def find_airports(value):
    from utils.airports import find_airports as lookup
    return lookup(value)


def get_airport(iata):
    from utils.airports import get_airport as lookup
    return lookup(iata)


def validate_trip(raw, today):
    from utils.validators import validate_trip as validator
    return validator(raw, today)


class TripInputFields(BaseModel):
    origin_iata: Optional[str] = None
    destination_iata: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    adults: Optional[int] = None
    rooms: Optional[int] = None
    flight_budget_inr: Optional[int] = None
    hotel_budget_inr: Optional[int] = None
    total_limit_inr: Optional[int] = None
    cabin_class: Optional[str] = None
    preferences: Optional[dict] = None


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _resolve_airport(value: str, label: str) -> str:
    while True:
        matches = find_airports(value)

        if not matches:
            print(f"No airport found for '{value}'.")
            value = _ask(f"{label} city or airport: ")
            continue

        if len(matches) == 1:
            airport = matches[0]
            print(f"Selected: {airport.city} - {airport.name} ({airport.iata})")
            return airport.iata

        print(f"\nMultiple airports found for {value}:")
        for index, airport in enumerate(matches, start=1):
            print(f"{index}. {airport.city} - {airport.name} ({airport.iata})")

        try:
            choice = int(_ask("Select airport number: "))
            if 1 <= choice <= len(matches):
                return matches[choice - 1].iata
        except ValueError:
            pass

        print("Invalid selection. Try again.")


def complete_missing(raw: dict, today: date) -> TripRequest:
    raw = dict(raw)

    prompts = {
        "origin_iata": "Origin city or airport: ",
        "destination_iata": "Destination city or airport: ",
        "start_date": "Departure date (DD-MM-YYYY): ",
        "end_date": "Return date (DD-MM-YYYY): ",
        "adults": "Number of adults: ",
        "rooms": "Number of rooms [1]: ",
        "flight_budget_inr": "Flight budget in INR: ",
        "hotel_budget_inr": "Hotel budget in INR: ",
        "total_limit_inr": "Total trip limit in INR (optional): ",
        "cabin_class": "Cabin class (economy/premium_economy/business/first): ",
    }

    required_fields = [
        "origin_iata",
        "destination_iata",
        "start_date",
        "end_date",
        "adults",
        "flight_budget_inr",
        "hotel_budget_inr",
    ]

    for field in required_fields:
        if raw.get(field) is None or str(raw[field]).strip() == "":
            if field in ("origin_iata", "destination_iata"):
                raw[field] = _resolve_airport("", field)
            else:
                raw[field] = _ask(prompts[field])

    if raw.get("rooms") is None:
        raw["rooms"] = 1

    if raw.get("cabin_class") is None:
        raw["cabin_class"] = "economy"

    while True:
        for field in ("origin_iata", "destination_iata"):
            if not get_airport(str(raw[field])):
                raw[field] = _resolve_airport(str(raw[field]), field)

        request, errors = validate_trip(raw, today)

        if request is not None:
            return request

        print("\nPlease correct the following:")
        for error in errors:
            print(f"- {error}")

        fields_to_ask = set()

        for error in errors:
            lower_error = error.lower()

            if "origin" in lower_error:
                fields_to_ask.add("origin_iata")

            if "destination" in lower_error:
                fields_to_ask.add("destination_iata")

            if "start date" in lower_error:
                fields_to_ask.add("start_date")

            if "end date" in lower_error:
                fields_to_ask.add("end_date")

            if "adult" in lower_error:
                fields_to_ask.add("adults")

            if "room" in lower_error:
                fields_to_ask.add("rooms")

            if "flight_budget_inr" in lower_error or "flight budget" in lower_error:
                fields_to_ask.add("flight_budget_inr")

            if "hotel_budget_inr" in lower_error or "hotel budget" in lower_error:
                fields_to_ask.add("hotel_budget_inr")

            if "total limit" in lower_error:
                fields_to_ask.add("total_limit_inr")

            if "cabin_class" in lower_error:
                fields_to_ask.add("cabin_class")

        if not fields_to_ask:
            raise ValueError(f"Unable to correct trip input: {errors}")

        for field in prompts:
            if field not in fields_to_ask:
                continue

            if field in ("origin_iata", "destination_iata"):
                raw[field] = _resolve_airport("", prompts[field])
            else:
                value = _ask(prompts[field])
                raw[field] = value if value else None

        if raw.get("total_limit_inr") is None:
            raw.pop("total_limit_inr", None)


def ask_trip_form(today: date) -> TripRequest:
    print("\n=== TripGenie - New Trip ===")
    return complete_missing({}, today)


async def parse_plain_request(text: str, llm: LLMClient) -> dict:
    result = await llm.generate_json(
        purpose="trip_input",
        system_prompt=(
            "Extract only explicitly provided trip details. "
            "Do not invent missing values. Dates must use DD-MM-YYYY. "
            "Budgets must be whole INR amounts. Use IATA airport codes "
            "where identifiable. Leave missing fields unset."
        ),
        facts={"user_request": text},
        schema=TripInputFields,
    )

    if result is None:
        print("AI could not parse the request. Falling back to the trip form.")
        return {}

    return result.model_dump(exclude_none=True)
