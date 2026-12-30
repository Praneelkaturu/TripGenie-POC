import re
from datetime import date, datetime
from typing import Optional

from core.schemas import TripRequest


def parse_date(text: str) -> date:
    """Parse a date in DD-MM-YYYY format."""
    try:
        return datetime.strptime(text, "%d-%m-%Y").date()
    except (TypeError, ValueError) as exc:
        raise ValueError("Date must be in DD-MM-YYYY format") from exc


def validate_trip(
    raw: dict,
    today: date,
) -> tuple[Optional[TripRequest], list[str]]:
    errors = []

    origin = str(raw.get("origin_iata", "")).strip().upper()
    destination = str(raw.get("destination_iata", "")).strip().upper()

    if not re.fullmatch(r"[A-Z]{3}", origin):
        errors.append("Origin must be a valid three-letter airport code.")

    if not re.fullmatch(r"[A-Z]{3}", destination):
        errors.append("Destination must be a valid three-letter airport code.")

    if origin and destination and origin == destination:
        errors.append("Origin and destination must be different.")

    try:
        start_date = parse_date(raw.get("start_date"))
    except ValueError:
        start_date = None
        errors.append("Start date must use DD-MM-YYYY format.")

    try:
        end_date = parse_date(raw.get("end_date"))
    except ValueError:
        end_date = None
        errors.append("End date must use DD-MM-YYYY format.")

    if start_date is not None:
        days_ahead = (start_date - today).days
        if days_ahead < 0:
            errors.append("Start date cannot be before today.")
        elif days_ahead > 330:
            errors.append("Start date cannot be more than 330 days ahead.")

    if start_date is not None and end_date is not None:
        nights = (end_date - start_date).days
        if nights <= 0:
            errors.append("End date must be after start date.")
        elif nights > 30:
            errors.append("Trip cannot exceed 30 nights.")

    def read_integer(field, default=None):
        value = raw.get(field, default)
        if value is None:
            return None
        try:
            if isinstance(value, bool):
                raise ValueError
            return int(value)
        except (TypeError, ValueError):
            errors.append(f"{field} must be an integer.")
            return None

    adults = read_integer("adults")
    rooms = read_integer("rooms", 1)
    flight_budget = read_integer("flight_budget_inr")
    hotel_budget = read_integer("hotel_budget_inr")
    total_limit = read_integer("total_limit_inr")

    if adults is not None and not 1 <= adults <= 9:
        errors.append("Adults must be between 1 and 9.")

    if rooms is not None and rooms < 1:
        errors.append("At least one room is required.")

    if rooms is not None and adults is not None:
        if rooms > adults:
            errors.append("Rooms cannot exceed adults.")
        if adults > rooms * 3:
            errors.append("Maximum 3 adults are allowed per room.")

    if flight_budget is not None and flight_budget <= 0:
        errors.append("Flight budget must be above 0.")

    if hotel_budget is not None and hotel_budget <= 0:
        errors.append("Hotel budget must be above 0.")

    if (
        total_limit is not None
        and flight_budget is not None
        and hotel_budget is not None
        and total_limit < max(flight_budget, hotel_budget)
    ):
        errors.append("Total limit must be at least the larger individual budget.")

    if errors:
        return None, errors

    try:
        request = TripRequest(
            origin_iata=origin,
            destination_iata=destination,
            start_date=start_date,
            end_date=end_date,
            adults=adults,
            rooms=rooms,
            flight_budget_inr=flight_budget,
            hotel_budget_inr=hotel_budget,
            total_limit_inr=total_limit,
            cabin_class=raw.get("cabin_class", "economy"),
            preferences=raw.get("preferences", {}),
            raw_request=raw.get("raw_request"),
        )
    except (TypeError, ValueError) as exc:
        return None, [str(exc)]

    return request, []
