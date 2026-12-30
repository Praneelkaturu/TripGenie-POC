import httpx
import pytest

from providers.base import ProviderError
from providers.serpapi_client import SerpApiClient
from storage.database import connect, init_db
from storage.cache_repository import make_request_hash, cache_put


@pytest.fixture
def db():
    conn = connect(":memory:")
    init_db(conn)
    yield conn
    conn.close()


class FakeHttpClient:
    def __init__(self, error=None):
        self.error = error
        self.calls = 0

    async def get(self, url, *, params, timeout):
        self.calls += 1

        if self.error:
            raise self.error

        raise AssertionError("HTTP should not be called in this test")


@pytest.mark.asyncio
async def test_cache_hit_does_not_call_http(db):
    params = {"engine": "google_flights", "departure_id": "HYD"}
    expected = {"flights": [{"price": 12000}]}

    request_hash = make_request_hash("serpapi", params)

    from datetime import datetime, timezone

    cache_put(
        db,
        request_hash,
        "serpapi",
        params,
        expected,
        30,
        datetime.now(timezone.utc),
    )

    http = FakeHttpClient()
    client = SerpApiClient("test-secret-key", http, db)

    result = await client.search(
        params,
        trip_id=None,
        ttl_minutes=30,
    )

    assert result == expected
    assert http.calls == 0

    row = db.execute(
        "SELECT from_cache, counts_against_quota FROM provider_calls"
    ).fetchone()

    assert row["from_cache"] == 1
    assert row["counts_against_quota"] == 0


@pytest.mark.asyncio
async def test_timeout_retries_twice_then_raises_provider_error(db, monkeypatch):
    api_key = "test-secret-key"
    http = FakeHttpClient(
        httpx.ReadTimeout(f"Request failed with api_key={api_key}")
    )

    delays = []

    async def fake_sleep(seconds):
        delays.append(seconds)

    monkeypatch.setattr("providers.serpapi_client.asyncio.sleep", fake_sleep)

    client = SerpApiClient(api_key, http, db)

    with pytest.raises(ProviderError) as exc_info:
        await client.search(
            {"engine": "google_flights", "departure_id": "HYD"},
            trip_id=None,
            ttl_minutes=30,
        )

    assert http.calls == 3
    assert delays == [1, 3]
    assert api_key not in str(exc_info.value)

    rows = db.execute(
        "SELECT error_message FROM provider_calls ORDER BY id"
    ).fetchall()

    assert len(rows) == 3
    assert all(api_key not in (row["error_message"] or "") for row in rows)
