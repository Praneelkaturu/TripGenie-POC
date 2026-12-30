import csv
from functools import lru_cache
from typing import Optional

from core.schemas import Airport


@lru_cache(maxsize=1)
def _load_airports_cached(path: str) -> tuple[Airport, ...]:
    airports = []

    with open(path, "r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            airports.append(Airport(**row))

    return tuple(airports)


def load_airports(path: str = "data/airports.csv") -> list[Airport]:
    """Load airport records from the CSV file."""
    return list(_load_airports_cached(path))


def find_airports(text: str) -> list[Airport]:
    """Find airports by IATA code or city, ignoring case."""
    if not isinstance(text, str) or not text.strip():
        return []

    query = text.strip().casefold()
    airports = load_airports()

    code_matches = [
        airport for airport in airports
        if airport.iata.casefold() == query
    ]

    other_matches = [
        airport for airport in airports
        if query in airport.city.casefold()
        or query in airport.name.casefold()
    ]

    return code_matches + [
        airport for airport in other_matches
        if airport not in code_matches
    ]


def get_airport(iata: str) -> Optional[Airport]:
    """Return an airport by IATA code, or None if not found."""
    if not isinstance(iata, str):
        return None

    code = iata.strip().upper()

    for airport in load_airports():
        if airport.iata == code:
            return airport

    return None
