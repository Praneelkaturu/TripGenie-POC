from datetime import date

import pytest

from utils.validators import parse_date, validate_trip


TODAY = date(2027, 1, 1)


def valid_trip():
    return {
        "origin_iata": "HYD",
        "destination_iata": "BKK",
        "start_date": "10-03-2027",
        "end_date": "15-03-2027",
        "adults": 2,
        "rooms": 1,
        "flight_budget_inr": 30000,
        "hotel_budget_inr": 25000,
    }


def test_parse_date():
    assert parse_date("10-03-2027") == date(2027, 3, 10)


def test_parse_date_invalid():
    with pytest.raises(ValueError):
        parse_date("31-02-2027")


def test_valid_trip():
    request, errors = validate_trip(valid_trip(), TODAY)
    assert request is not None
    assert errors == []
    assert request.nights == 5


def test_same_airports_rejected():
    raw = valid_trip()
    raw["destination_iata"] = "HYD"
    request, errors = validate_trip(raw, TODAY)
    assert request is None
    assert errors


def test_invalid_airport_code_format():
    raw = valid_trip()
    raw["origin_iata"] = "HYD1"
    request, errors = validate_trip(raw, TODAY)
    assert request is None
    assert errors


def test_start_date_in_past():
    raw = valid_trip()
    raw["start_date"] = "31-12-2026"
    assert validate_trip(raw, TODAY)[0] is None


def test_start_date_over_330_days():
    raw = valid_trip()
    raw["start_date"] = "01-12-2027"
    assert validate_trip(raw, TODAY)[0] is None


def test_end_date_not_after_start():
    raw = valid_trip()
    raw["end_date"] = "10-03-2027"
    assert validate_trip(raw, TODAY)[0] is None


def test_trip_over_30_nights():
    raw = valid_trip()
    raw["end_date"] = "15-04-2027"
    assert validate_trip(raw, TODAY)[0] is None


@pytest.mark.parametrize("adults", [0, 10])
def test_invalid_adults(adults):
    raw = valid_trip()
    raw["adults"] = adults
    assert validate_trip(raw, TODAY)[0] is None


def test_zero_rooms():
    raw = valid_trip()
    raw["rooms"] = 0
    assert validate_trip(raw, TODAY)[0] is None


def test_rooms_exceed_adults():
    raw = valid_trip()
    raw["rooms"] = 3
    assert validate_trip(raw, TODAY)[0] is None


def test_more_than_three_adults_per_room():
    raw = valid_trip()
    raw["adults"] = 4
    raw["rooms"] = 1
    assert validate_trip(raw, TODAY)[0] is None


def test_zero_flight_budget():
    raw = valid_trip()
    raw["flight_budget_inr"] = 0
    assert validate_trip(raw, TODAY)[0] is None


def test_zero_hotel_budget():
    raw = valid_trip()
    raw["hotel_budget_inr"] = 0
    assert validate_trip(raw, TODAY)[0] is None


def test_total_limit_below_larger_budget():
    raw = valid_trip()
    raw["total_limit_inr"] = 20000
    assert validate_trip(raw, TODAY)[0] is None
def test_missing_adults():
    raw = valid_trip()
    del raw["adults"]
    request, errors = validate_trip(raw, TODAY)
    assert request is None
    assert errors


def test_non_numeric_budget():
    raw = valid_trip()
    raw["flight_budget_inr"] = "abc"
    request, errors = validate_trip(raw, TODAY)
    assert request is None
    assert errors


def test_missing_start_date():
    raw = valid_trip()
    raw["start_date"] = None
    request, errors = validate_trip(raw, TODAY)
    assert request is None
    assert errors
