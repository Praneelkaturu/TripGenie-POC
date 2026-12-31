import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from storage.database import connect, init_db, cleanup


@pytest.fixture
def db():
    conn = connect(":memory:")
    init_db(conn, airports_csv=None)
    yield conn
    conn.close()


EXPECTED_COLUMNS = {
    "app_meta": {
        "key", "value"
    },
    "login_attempts": {
        "id", "attempted_at", "success"
    },
    "airports": {
        "iata", "name", "city", "country_code",
        "latitude", "longitude", "timezone"
    },
    "trips": {
        "trip_id", "created_at", "completed_at", "status",
        "data_mode", "raw_request", "origin_iata",
        "destination_iata", "start_date", "end_date",
        "nights", "adults", "rooms", "cabin_class",
        "flight_budget_inr", "hotel_budget_inr",
        "total_limit_inr", "preferences_json", "duration_ms"
    },
    "agent_runs": {
        "id", "trip_id", "agent_name", "status", "attempts",
        "started_at", "finished_at", "result_count",
        "warnings_json", "error_message"
    },
    "weather_reports": {
        "id", "trip_id", "kind", "temp_min_c", "temp_max_c",
        "rain_mm_per_day", "rain_probability_pct",
        "humidity_pct", "wind_kmh", "alerts_json",
        "suitability_score", "confidence", "advice_text",
        "source", "checked_at"
    },
    "flight_offers": {
        "offer_id", "trip_id", "provider", "airlines",
        "flight_numbers", "out_depart_at", "out_arrive_at",
        "ret_depart_at", "ret_arrive_at", "stops",
        "total_minutes", "layovers_json", "price_inr",
        "baggage_note", "extensions_json", "booking_token",
        "departure_token", "booking_url", "checked_at", "status"
    },
    "hotel_offers": {
        "offer_id", "trip_id", "provider", "property_token",
        "name", "hotel_class", "overall_rating", "reviews_count",
        "rating_source", "location_rating", "latitude",
        "longitude", "nearby_json", "amenities_json",
        "breakfast_included", "free_cancellation",
        "rate_per_night_inr", "total_price_inr",
        "total_is_estimated", "taxes_included", "price_source",
        "booking_url", "checked_at", "status"
    },
    "combinations": {
        "id", "trip_id", "flight_offer_id", "hotel_offer_id",
        "total_inr", "within_budget", "over_budget_inr",
        "score_flight_value", "score_hotel_value",
        "score_flight_convenience", "score_hotel_quality",
        "overall_score", "missing_data_json", "rank"
    },
    "recommendations": {
        "id", "trip_id", "combination_id", "label",
        "position", "explanation", "explanation_source", "shown_at"
    },
    "provider_calls": {
        "id", "trip_id", "provider", "endpoint", "request_hash",
        "http_status", "from_cache", "counts_against_quota",
        "duration_ms", "called_at", "error_message"
    },
    "api_cache": {
        "request_hash", "provider", "params_json",
        "response_json", "fetched_at", "expires_at"
    },
    "llm_calls": {
        "id", "trip_id", "purpose", "model", "prompt_chars",
        "response_chars", "duration_ms", "valid_output",
        "retried", "used_fallback", "created_at"
    },
}


def create_trip(db, trip_id, created_at):
    db.execute(
        """
        INSERT INTO trips (
            trip_id, created_at, status, data_mode,
            origin_iata, destination_iata,
            start_date, end_date, nights, adults, rooms,
            cabin_class, flight_budget_inr, hotel_budget_inr
        )
        VALUES (?, ?, 'completed', 'mock',
                'HYD', 'BKK', '2027-03-10', '2027-03-15',
                5, 2, 1, 'economy', 30000, 25000)
        """,
        (trip_id, created_at),
    )


def test_all_tables_exist(db):
    rows = db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()

    actual_tables = {row["name"] for row in rows}

    assert set(EXPECTED_COLUMNS).issubset(actual_tables)


@pytest.mark.parametrize(
    "table, expected_columns",
    EXPECTED_COLUMNS.items(),
)
def test_table_columns_match_guide(db, table, expected_columns):
    rows = db.execute(
        f"PRAGMA table_info({table})"
    ).fetchall()

    actual_columns = {row["name"] for row in rows}

    assert actual_columns == expected_columns


def test_required_indexes_exist(db):
    rows = db.execute(
        "SELECT name FROM sqlite_master WHERE type='index'"
    ).fetchall()

    actual_indexes = {row["name"] for row in rows}

    expected_indexes = {
        "idx_flight_offers_trip_id",
        "idx_hotel_offers_trip_id",
        "idx_combinations_trip_rank",
        "idx_provider_calls_called_at",
        "idx_api_cache_expires_at",
        "idx_airports_city",
    }

    assert expected_indexes.issubset(actual_indexes)


def test_schema_version_is_one(db):
    row = db.execute(
        "SELECT value FROM app_meta WHERE key = 'schema_version'"
    ).fetchone()

    assert row["value"] == "1"


def test_trip_airport_foreign_keys(db):
    db.execute(
        """
        INSERT INTO airports (iata, name, city, country_code)
        VALUES ('HYD', 'Rajiv Gandhi International Airport',
                'Hyderabad', 'IN')
        """
    )

    db.execute(
        """
        INSERT INTO airports (iata, name, city, country_code)
        VALUES ('BKK', 'Suvarnabhumi Airport', 'Bangkok', 'TH')
        """
    )

    now = datetime.now(timezone.utc).isoformat()
    create_trip(db, "trip-valid", now)
    db.commit()

    trip = db.execute(
        "SELECT trip_id FROM trips WHERE trip_id = 'trip-valid'"
    ).fetchone()

    assert trip["trip_id"] == "trip-valid"

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            INSERT INTO trips (
                trip_id, created_at, status, data_mode,
                origin_iata, destination_iata
            )
            VALUES ('trip-invalid', ?, 'pending', 'mock',
                    'XXX', 'YYY')
            """,
            (now,),
        )


def test_deleting_trip_cascades_to_related_records(db):
    db.execute(
        """
        INSERT INTO airports (iata, name, city, country_code)
        VALUES ('HYD', 'Hyderabad Airport', 'Hyderabad', 'IN')
        """
    )
    db.execute(
        """
        INSERT INTO airports (iata, name, city, country_code)
        VALUES ('BKK', 'Bangkok Airport', 'Bangkok', 'TH')
        """
    )

    now = datetime.now(timezone.utc).isoformat()
    create_trip(db, "trip-delete", now)

    db.execute(
        """
        INSERT INTO flight_offers (
            offer_id, trip_id, provider, price_inr, status
        )
        VALUES ('FL001', 'trip-delete', 'mock', 20000, 'available')
        """
    )

    db.execute(
        """
        INSERT INTO hotel_offers (
            offer_id, trip_id, provider, name,
            total_price_inr, status
        )
        VALUES ('HT001', 'trip-delete', 'mock',
                'Sample Hotel', 15000, 'available')
        """
    )

    db.execute(
        """
        INSERT INTO agent_runs (trip_id, agent_name, status)
        VALUES ('trip-delete', 'flight', 'success')
        """
    )

    db.execute(
        """
        INSERT INTO weather_reports (trip_id, kind)
        VALUES ('trip-delete', 'forecast')
        """
    )

    db.execute(
        """
        INSERT INTO combinations (
            trip_id, flight_offer_id, hotel_offer_id, total_inr
        )
        VALUES ('trip-delete', 'FL001', 'HT001', 35000)
        """
    )

    db.execute(
        """
        INSERT INTO recommendations (
            trip_id, combination_id, label
        )
        VALUES (
            'trip-delete', 1, 'best_overall'
        )
        """
    )

    db.execute(
        """
        INSERT INTO provider_calls (trip_id, provider)
        VALUES ('trip-delete', 'mock')
        """
    )

    db.execute(
        """
        INSERT INTO llm_calls (trip_id, purpose, model)
        VALUES ('trip-delete', 'explain_weather', 'mock-model')
        """
    )

    db.commit()

    db.execute(
        "DELETE FROM trips WHERE trip_id = ?",
        ("trip-delete",),
    )
    db.commit()

    related_tables = [
        "agent_runs",
        "weather_reports",
        "flight_offers",
        "hotel_offers",
        "combinations",
        "recommendations",
    ]

    for table in related_tables:
        count = db.execute(
            f"SELECT COUNT(*) FROM {table} WHERE trip_id = ?",
            ("trip-delete",),
        ).fetchone()[0]

        assert count == 0, f"{table} was not cascaded"

def test_usage_records_survive_trip_deletion(db):
    now = datetime.now(timezone.utc).isoformat()
    db.execute(
        "INSERT INTO airports (iata, name, city, country_code) "
        "VALUES ('HYD', 'Hyderabad Airport', 'Hyderabad', 'IN'), "
        "('BKK', 'Bangkok Airport', 'Bangkok', 'TH')"
    )
    create_trip(db, "trip-delete", now)

    db.execute(
        "INSERT INTO provider_calls "
        "(trip_id, provider, counts_against_quota, called_at) "
        "VALUES ('trip-delete', 'serpapi', 1, ?)",
        (now,),
    )
    db.execute(
        "INSERT INTO llm_calls (trip_id, purpose, model) "
        "VALUES ('trip-delete', 'test', 'mock-model')"
    )

    db.execute("DELETE FROM trips WHERE trip_id = 'trip-delete'")

    for table in ("provider_calls", "llm_calls"):
        total = db.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]
        unlinked = db.execute(
            f"SELECT COUNT(*) FROM {table} WHERE trip_id IS NULL"
        ).fetchone()[0]

        assert total == 1
        assert unlinked == 1


@pytest.mark.parametrize(
    "column",
    ["flight_budget_inr", "hotel_budget_inr"],
)
def test_budgets_must_be_above_zero(db, column):
    db.execute(
        "INSERT INTO airports (iata, name, city, country_code) "
        "VALUES ('HYD', 'Hyderabad Airport', 'Hyderabad', 'IN'), "
        "('BKK', 'Bangkok Airport', 'Bangkok', 'TH')"
    )

    with pytest.raises(Exception):
        db.execute(
            f"INSERT INTO trips "
            f"(trip_id, origin_iata, destination_iata, {column}) "
            "VALUES ('trip-budget', 'HYD', 'BKK', 0)"
        )


def test_same_offer_can_be_saved_for_two_trips(db):
    db.execute(
        "INSERT INTO airports (iata, name, city, country_code) "
        "VALUES ('HYD', 'Hyderabad Airport', 'Hyderabad', 'IN'), "
        "('BKK', 'Bangkok Airport', 'Bangkok', 'TH')"
    )
    now = datetime.now(timezone.utc).isoformat()

    for trip_id in ("trip-a", "trip-b"):
        create_trip(db, trip_id, now)

        db.execute(
            "INSERT INTO flight_offers "
            "(offer_id, trip_id, provider, price_inr) "
            "VALUES ('FL001', ?, 'mock', 8500)",
            (trip_id,),
        )
        db.execute(
            "INSERT INTO hotel_offers "
            "(offer_id, trip_id, provider, total_price_inr) "
            "VALUES ('HT001', ?, 'mock', 15000)",
            (trip_id,),
        )
        db.execute(
            "INSERT INTO combinations "
            "(trip_id, flight_offer_id, hotel_offer_id, total_inr) "
            "VALUES (?, 'FL001', 'HT001', 23500)",
            (trip_id,),
        )

    assert db.execute(
        "SELECT COUNT(*) FROM flight_offers WHERE offer_id = 'FL001'"
    ).fetchone()[0] == 2

    assert db.execute(
        "SELECT COUNT(*) FROM hotel_offers WHERE offer_id = 'HT001'"
    ).fetchone()[0] == 2


def test_init_db_loads_airports_from_csv(tmp_path):
    csv_file = tmp_path / "airports.csv"
    csv_file.write_text(
        "iata,name,city,country_code,latitude,longitude,timezone\n"
        "HYD,Rajiv Gandhi International Airport,Hyderabad,IN,17.24,78.43,Asia/Kolkata\n"
        "BKK,Suvarnabhumi Airport,Bangkok,TH,13.69,100.75,Asia/Bangkok\n",
        encoding="utf-8",
    )

    conn = connect(":memory:")
    try:
        init_db(conn, airports_csv=csv_file)
        init_db(conn, airports_csv=csv_file)

        assert conn.execute(
            "SELECT COUNT(*) FROM airports"
        ).fetchone()[0] == 2

        now = datetime.now(timezone.utc).isoformat()
        create_trip(conn, "trip-airports", now)
    finally:
        conn.close()

def test_cleanup_deletes_old_trip_and_keeps_recent_trip(db):
    now = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)

    db.execute(
        """
        INSERT INTO airports (iata, name, city, country_code)
        VALUES ('HYD', 'Hyderabad Airport', 'Hyderabad', 'IN')
        """
    )
    db.execute(
        """
        INSERT INTO airports (iata, name, city, country_code)
        VALUES ('BKK', 'Bangkok Airport', 'Bangkok', 'TH')
        """
    )

    old_date = (now - timedelta(days=91)).isoformat()
    recent_date = (now - timedelta(days=89)).isoformat()

    create_trip(db, "trip-old", old_date)
    create_trip(db, "trip-recent", recent_date)

    db.execute(
        """
        INSERT INTO api_cache (
            request_hash, provider, response_json,
            fetched_at, expires_at
        )
        VALUES ('expired-hash', 'mock', '{}', ?, ?)
        """,
        (
            (now - timedelta(hours=2)).isoformat(),
            (now - timedelta(hours=1)).isoformat(),
        ),
    )

    db.execute(
        """
        INSERT INTO api_cache (
            request_hash, provider, response_json,
            fetched_at, expires_at
        )
        VALUES ('valid-hash', 'mock', '{}', ?, ?)
        """,
        (
            (now - timedelta(hours=1)).isoformat(),
            (now + timedelta(hours=1)).isoformat(),
        ),
    )

    db.commit()

    deleted = cleanup(db, retention_days=90, now=now)

    assert deleted == 1

    old_exists = db.execute(
        "SELECT trip_id FROM trips WHERE trip_id = 'trip-old'"
    ).fetchone()

    recent_exists = db.execute(
        "SELECT trip_id FROM trips WHERE trip_id = 'trip-recent'"
    ).fetchone()

    assert old_exists is None
    assert recent_exists is not None

    expired_cache = db.execute(
        "SELECT request_hash FROM api_cache WHERE request_hash = 'expired-hash'"
    ).fetchone()

    valid_cache = db.execute(
        "SELECT request_hash FROM api_cache WHERE request_hash = 'valid-hash'"
    ).fetchone()

    assert expired_cache is None
    assert valid_cache is not None
