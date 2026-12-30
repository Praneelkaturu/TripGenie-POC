import json
from datetime import datetime, timezone

import pytest

from storage.database import connect, init_db
from storage.cache_repository import (
    make_request_hash,
    cache_get,
    cache_put,
    log_provider_call,
    searches_used_this_month,
    log_llm_call,
)


@pytest.fixture
def db():
    conn = connect(":memory:")
    init_db(conn)
    yield conn
    conn.close()


def test_hash_ignores_api_key():
    params1 = {"origin": "HYD", "destination": "BKK", "api_key": "KEY1"}
    params2 = {"origin": "HYD", "destination": "BKK", "api_key": "KEY2"}

    hash1 = make_request_hash("serpapi", params1)
    hash2 = make_request_hash("serpapi", params2)

    assert hash1 == hash2
    assert len(hash1) == 64


def test_hash_is_independent_of_parameter_order():
    params1 = {"origin": "HYD", "destination": "BKK"}
    params2 = {"destination": "BKK", "origin": "HYD"}

    assert make_request_hash("serpapi", params1) == make_request_hash(
        "serpapi", params2
    )


def test_cache_put_and_get(db):
    now = datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)
    request_hash = make_request_hash("serpapi", {"origin": "HYD"})

    response = {"flights": [{"price": 12000}]}

    cache_put(
        db, request_hash, "serpapi",
        {"origin": "HYD"}, response, 30, now
    )

    result = cache_get(db, request_hash, now)

    assert result == response


def test_expired_cache_entry_is_not_returned(db):
    now = datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)
    request_hash = make_request_hash("serpapi", {"origin": "HYD"})

    cache_put(
        db, request_hash, "serpapi",
        {"origin": "HYD"}, {"flights": []}, 1, now
    )

    later = datetime(2026, 12, 30, 10, 2, tzinfo=timezone.utc)

    assert cache_get(db, request_hash, later) is None


def test_missing_cache_returns_none(db):
    now = datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)

    assert cache_get(db, "missing-hash", now) is None


def test_log_provider_call(db):
    log_provider_call(
        db,
        trip_id=None,
        provider="serpapi",
        endpoint="google_flights",
        request_hash="abc123",
        http_status=200,
        from_cache=False,
        counts_against_quota=True,
        duration_ms=500,
    )

    row = db.execute(
        "SELECT * FROM provider_calls"
    ).fetchone()

    assert row["provider"] == "serpapi"
    assert row["http_status"] == 200
    assert row["from_cache"] == 0
    assert row["counts_against_quota"] == 1
    assert row["duration_ms"] == 500


def test_searches_used_this_month_counts_only_quota_calls(db):
    now = datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)

    db.execute(
        """
        INSERT INTO provider_calls (
            provider, endpoint, counts_against_quota, called_at
        ) VALUES (?, ?, ?, ?)
        """,
        ("serpapi", "flights", 1, "2026-12-05T10:00:00+00:00"),
    )

    db.execute(
        """
        INSERT INTO provider_calls (
            provider, endpoint, counts_against_quota, called_at
        ) VALUES (?, ?, ?, ?)
        """,
        ("serpapi", "hotels", 0, "2026-12-10T10:00:00+00:00"),
    )

    db.execute(
        """
        INSERT INTO provider_calls (
            provider, endpoint, counts_against_quota, called_at
        ) VALUES (?, ?, ?, ?)
        """,
        ("serpapi", "flights", 1, "2026-11-30T10:00:00+00:00"),
    )

    db.commit()

    assert searches_used_this_month(db, now) == 1


def test_log_llm_call(db):
    log_llm_call(
        db,
        trip_id=None,
        purpose="flight_analysis",
        model="qwen3.5:4b",
        prompt_chars=1000,
        response_chars=500,
        duration_ms=1200,
        valid_output=True,
        retried=False,
        used_fallback=False,
    )

    row = db.execute(
        "SELECT * FROM llm_calls"
    ).fetchone()

    assert row["purpose"] == "flight_analysis"
    assert row["model"] == "qwen3.5:4b"
    assert row["prompt_chars"] == 1000
    assert row["response_chars"] == 500
    assert row["duration_ms"] == 1200
    assert row["valid_output"] == 1
    assert row["retried"] == 0
    assert row["used_fallback"] == 0
