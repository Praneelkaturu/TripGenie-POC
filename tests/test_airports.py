from utils.airports import load_airports, find_airports, get_airport


def test_load_airports():
    airports = load_airports()
    assert len(airports) >= 40


def test_hyd_search():
    results = find_airports("hyd")
    assert results
    assert results[0].iata == "HYD"


def test_london_returns_multiple_airports():
    results = find_airports("London")
    assert len(results) > 1


def test_unknown_city_returns_empty_list():
    assert find_airports("Unknown City") == []


def test_get_airport():
    airport = get_airport("HYD")
    assert airport is not None
    assert airport.city == "Hyderabad"


def test_get_airport_case_insensitive():
    assert get_airport("hyd").iata == "HYD"


def test_unknown_airport_returns_none():
    assert get_airport("XYZ") is None
