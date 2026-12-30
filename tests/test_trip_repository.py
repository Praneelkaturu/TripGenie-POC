from datetime import date, datetime, timedelta, timezone
import sqlite3

import pytest

from storage.database import init_db
from storage.trip_repository import (
    save_trip,
    update_trip_status,
    save_agent_run,
    save_weather,
    save_offers,
    save_combinations,
    save_recommendations,
    list_trips,
    load_trip,
    record_login,
    failures_in_last_minutes,
)

from core.schemas import (
    TripRequest,
    FlightOffer,
    HotelOffer,
    WeatherReport,
    AgentEnvelope,
    Combination,
    Recommendation,
    ScoreBreakdown,
    Label,
)


NOW = datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    init_db(connection)
    connection.execute(
        """
        INSERT INTO airports
        (iata, name, city, country_code, latitude, longitude, timezone)
        VALUES
        ('HYD', 'Hyderabad Airport', 'Hyderabad', 'IN', 17.2, 78.4, 'Asia/Kolkata'),
        ('DEL', 'Delhi Airport', 'Delhi', 'IN', 28.5, 77.1, 'Asia/Kolkata')
        """
    )
    connection.commit()
    yield connection
    connection.close()


@pytest.fixture
def sample_trip():
    return TripRequest(
        origin_iata="HYD",
        destination_iata="DEL",
        start_date=date(2027, 3, 10),
        end_date=date(2027, 3, 15),
        adults=2,
        rooms=1,
        flight_budget_inr=30000,
        hotel_budget_inr=25000,
        total_limit_inr=55000,
        raw_request="Trip from Hyderabad to Delhi",
    )


@pytest.fixture
def sample_flight():
    return FlightOffer(
        offer_id="FL001",
        provider="mock",
        airlines=["IndiGo"],
        flight_numbers=["6E201"],
        out_depart_at=NOW,
        out_arrive_at=NOW + timedelta(hours=2),
        stops=0,
        total_minutes=120,
        price_inr=12000,
        checked_at=NOW,
    )


@pytest.fixture
def sample_hotel():
    return HotelOffer(
        offer_id="HT001",
        provider="mock",
        name="Sample Hotel",
        hotel_class=4,
        overall_rating=4.5,
        total_price_inr=20000,
        checked_at=NOW,
    )


@pytest.fixture
def sample_weather():
    return WeatherReport(
        kind="forecast",
        temp_min_c=22.0,
        temp_max_c=30.0,
        rain_mm_per_day=1.5,
        confidence="high",
        checked_at=NOW,
    )


@pytest.fixture
def sample_combination(sample_flight, sample_hotel):
    return Combination(
        flight=sample_flight,
        hotel=sample_hotel,
        total_inr=32000,
        within_budget=True,
        scores=ScoreBreakdown(
            flight_value=90,
            hotel_value=85,
            flight_convenience=80,
            hotel_quality=88,
            overall=86,
        ),
        rank=1,
    )


def test_save_trip(conn, sample_trip):
    save_trip(conn, "TRIP001", sample_trip, "pending", "mock")

    row = conn.execute(
        "SELECT * FROM trips WHERE trip_id = ?",
        ("TRIP001",),
    ).fetchone()

    assert row is not None
    assert row["origin_iata"] == "HYD"
    assert row["destination_iata"] == "DEL"
    assert row["nights"] == 5
    assert row["adults"] == 2
    assert row["data_mode"] == "mock"


def test_update_trip_status(conn, sample_trip):
    save_trip(conn, "TRIP002", sample_trip, "pending", "mock")

    update_trip_status(conn, "TRIP002", "completed", 1500)

    row = conn.execute(
        "SELECT status, duration_ms, completed_at FROM trips WHERE trip_id = ?",
        ("TRIP002",),
    ).fetchone()

    assert row["status"] == "completed"
    assert row["duration_ms"] == 1500
    assert row["completed_at"] is not None


def test_save_agent_run(conn, sample_trip, sample_flight):
    save_trip(conn, "TRIP003", sample_trip, "running", "mock")

    envelope = AgentEnvelope(
        agent_name="flight_agent",
        status="success",
        search_timestamp=NOW,
        data_mode="mock",
        results=[sample_flight],
        warnings=["Test warning"],
    )

    save_agent_run(
        conn,
        "TRIP003",
        envelope,
        attempts=1,
        started_at=NOW,
        finished_at=NOW + timedelta(seconds=2),
    )

    row = conn.execute(
        "SELECT * FROM agent_runs WHERE trip_id = ?",
        ("TRIP003",),
    ).fetchone()

    assert row["agent_name"] == "flight_agent"
    assert row["status"] == "success"
    assert row["attempts"] == 1
    assert row["result_count"] == 1


def test_save_weather(conn, sample_trip, sample_weather):
    save_trip(conn, "TRIP004", sample_trip, "running", "mock")
    save_weather(conn, "TRIP004", sample_weather)

    row = conn.execute(
        "SELECT * FROM weather_reports WHERE trip_id = ?",
        ("TRIP004",),
    ).fetchone()

    assert row["kind"] == "forecast"
    assert row["temp_min_c"] == 22.0
    assert row["temp_max_c"] == 30.0
    assert row["confidence"] == "high"


def test_save_offers(conn, sample_trip, sample_flight, sample_hotel):
    save_trip(conn, "TRIP005", sample_trip, "running", "mock")

    save_offers(
        conn,
        "TRIP005",
        [sample_flight],
        [sample_hotel],
    )

    flight = conn.execute(
        "SELECT * FROM flight_offers WHERE offer_id = ?",
        ("FL001",),
    ).fetchone()

    hotel = conn.execute(
        "SELECT * FROM hotel_offers WHERE offer_id = ?",
        ("HT001",),
    ).fetchone()

    assert flight["provider"] == "mock"
    assert flight["price_inr"] == 12000
    assert hotel["name"] == "Sample Hotel"
    assert hotel["total_price_inr"] == 20000


def test_save_combinations(conn, sample_trip, sample_flight, sample_hotel, sample_combination):
    save_trip(conn, "TRIP006", sample_trip, "running", "mock")
    save_offers(conn, "TRIP006", [sample_flight], [sample_hotel])

    combo_ids = save_combinations(
        conn,
        "TRIP006",
        [sample_combination],
    )

    key = ("FL001", "HT001")
    assert key in combo_ids

    row = conn.execute(
        "SELECT * FROM combinations WHERE id = ?",
        (combo_ids[key],),
    ).fetchone()

    assert row["total_inr"] == 32000
    assert row["within_budget"] == 1
    assert row["overall_score"] == 86
    assert row["rank"] == 1


def test_save_recommendations(
    conn, sample_trip, sample_flight, sample_hotel, sample_combination
):
    save_trip(conn, "TRIP007", sample_trip, "running", "mock")
    save_offers(conn, "TRIP007", [sample_flight], [sample_hotel])

    combo_ids = save_combinations(
        conn,
        "TRIP007",
        [sample_combination],
    )

    recommendation = Recommendation(
        combination=sample_combination,
        label=Label.BEST_OVERALL,
        position=1,
        explanation="Best overall option",
        explanation_source="template",
    )

    save_recommendations(
        conn,
        "TRIP007",
        [recommendation],
        combo_ids,
    )

    row = conn.execute(
        "SELECT * FROM recommendations WHERE trip_id = ?",
        ("TRIP007",),
    ).fetchone()

    assert row["label"] == "best_overall"
    assert row["position"] == 1
    assert row["explanation"] == "Best overall option"
    assert row["combination_id"] == combo_ids[("FL001", "HT001")]


def test_list_trips_newest_first(conn, sample_trip):
    save_trip(conn, "TRIP008", sample_trip, "pending", "mock")
    save_trip(conn, "TRIP009", sample_trip, "pending", "mock")

    conn.execute(
        "UPDATE trips SET created_at = ? WHERE trip_id = ?",
        ("2026-12-29T10:00:00+00:00", "TRIP008"),
    )
    conn.execute(
        "UPDATE trips SET created_at = ? WHERE trip_id = ?",
        ("2026-12-30T10:00:00+00:00", "TRIP009"),
    )
    conn.commit()

    trips = list_trips(conn, limit=2)

    assert len(trips) == 2
    assert trips[0]["trip_id"] == "TRIP009"
    assert trips[1]["trip_id"] == "TRIP008"

    assert len(list_trips(conn, limit=1)) == 1


def test_login_failure_count(conn):
    record_login(conn, False)
    record_login(conn, False)
    record_login(conn, True)

    assert failures_in_last_minutes(conn, 5) == 2


def test_load_complete_trip(
    conn, sample_trip, sample_flight, sample_hotel,
    sample_weather, sample_combination
):
    save_trip(conn, "TRIP010", sample_trip, "running", "mock")
    save_weather(conn, "TRIP010", sample_weather)
    save_offers(conn, "TRIP010", [sample_flight], [sample_hotel])

    combo_ids = save_combinations(
        conn, "TRIP010", [sample_combination]
    )

    recommendation = Recommendation(
        combination=sample_combination,
        label=Label.BEST_OVERALL,
        position=1,
        explanation="Best overall option",
    )
    save_recommendations(conn, "TRIP010", [recommendation], combo_ids)

    loaded = load_trip(conn, "TRIP010")

    assert loaded is not None
    assert loaded["request"].origin_iata == sample_trip.origin_iata
    assert loaded["request"].destination_iata == sample_trip.destination_iata
    assert loaded["weather"].kind == sample_weather.kind
    assert len(loaded["recommendations"]) == 1

    loaded_rec = loaded["recommendations"][0]
    assert loaded_rec.combination.flight.offer_id == "FL001"
    assert loaded_rec.combination.hotel.offer_id == "HT001"
    assert loaded_rec.combination.total_inr == 32000
    assert loaded_rec.label == Label.BEST_OVERALL


def test_login_failures_respect_time_window(conn):
    old_time = (
        datetime.now(timezone.utc) - timedelta(minutes=15)
    ).isoformat()

    conn.execute(
        """
        INSERT INTO login_attempts (attempted_at, success)
        VALUES (?, 0)
        """,
        (old_time,),
    )
    conn.commit()

    record_login(conn, False)
    record_login(conn, False)
    record_login(conn, True)

    assert failures_in_last_minutes(conn, 5) == 2
