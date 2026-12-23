import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from storage.database import connect, init_db, cleanup


@pytest.fixture
def db():
    conn = connect(":memory:")
    init_db(conn)
    yield conn
    conn.close()


def test_all_tables_exist(db):
    expected_tables = {
        "app_meta",
        "login_attempts",
        "airports",
        "trips",
        "agent_runs",
        "weather_reports",
        "flight_offers",
        "hotel_offers",
        "combinations",
        "recommendations",
        "provider_calls",
        "api_cache",
        "llm_calls",
    }

    rows = db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()

    actual_tables = {row["name"] for row in rows}

    assert expected_tables.issubset(actual_tables)


def test_schema_version_is_one(db):
    row = db.execute(
        "SELECT value FROM app_meta WHERE key = 'schema_version'"
    ).fetchone()

    assert row["value"] == "1"


def test_deleting_trip_deletes_its_offers(db):
    now = datetime.now(timezone.utc).isoformat()

    cursor = db.execute(
        """
        INSERT INTO trips (
            origin, destination, departure_date,
            return_date, budget, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        ("HYD", "BKK", "2027-03-10", "2027-03-15", 55000, now)
    )
    trip_id = cursor.lastrowid

    db.execute(
        """
        INSERT INTO flight_offers
        (trip_id, airline, price, currency)
        VALUES (?, ?, ?, ?)
        """,
        (trip_id, "Sample Airline", 20000, "INR")
    )

    db.execute(
        """
        INSERT INTO hotel_offers
        (trip_id, hotel_name, price, currency)
        VALUES (?, ?, ?, ?)
        """,
        (trip_id, "Sample Hotel", 15000, "INR")
    )
    db.commit()

    db.execute("DELETE FROM trips WHERE id = ?", (trip_id,))
    db.commit()

    flight_count = db.execute(
        "SELECT COUNT(*) FROM flight_offers WHERE trip_id = ?",
        (trip_id,)
    ).fetchone()[0]

    hotel_count = db.execute(
        "SELECT COUNT(*) FROM hotel_offers WHERE trip_id = ?",
        (trip_id,)
    ).fetchone()[0]

    assert flight_count == 0
    assert hotel_count == 0


def test_cleanup_deletes_old_trip_and_keeps_recent_trip(db):
    now = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)

    old_date = (now - timedelta(days=91)).isoformat()
    recent_date = (now - timedelta(days=89)).isoformat()

    old_trip = db.execute(
        """
        INSERT INTO trips (
            origin, destination, departure_date,
            return_date, budget, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        ("HYD", "BKK", "2026-09-23", "2026-09-28", 55000, old_date)
    ).lastrowid

    recent_trip = db.execute(
        """
        INSERT INTO trips (
            origin, destination, departure_date,
            return_date, budget, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        ("HYD", "BKK", "2026-09-25", "2026-09-30", 55000, recent_date)
    ).lastrowid

    db.commit()

    deleted = cleanup(db, retention_days=90, now=now)

    assert deleted == 1

    old_exists = db.execute(
        "SELECT id FROM trips WHERE id = ?", (old_trip,)
    ).fetchone()

    recent_exists = db.execute(
        "SELECT id FROM trips WHERE id = ?", (recent_trip,)
    ).fetchone()

    assert old_exists is None
    assert recent_exists is not None
