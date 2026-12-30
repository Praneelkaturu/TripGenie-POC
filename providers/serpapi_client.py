import asyncio
import time
from datetime import datetime, timezone
from typing import Optional

import httpx

from providers.base import ProviderError, QuotaExceeded
from storage.cache_repository import (
    make_request_hash,
    cache_get,
    cache_put,
    log_provider_call,
    searches_used_this_month,
)
from utils.logger import redact


class SerpApiClient:
    ENDPOINT = "https://serpapi.com/search.json"
    PROVIDER = "serpapi"
    MAX_MONTHLY_SEARCHES = 250
    TIMEOUT_SECONDS = 20

    def __init__(self, api_key: str, http: httpx.AsyncClient, conn):
        self.api_key = api_key
        self.http = http
        self.conn = conn

    async def search(
        self,
        params: dict,
        *,
        trip_id: Optional[str],
        ttl_minutes: int,
        no_cache: bool = False,
    ) -> dict:
        now = datetime.now(timezone.utc)
        request_hash = make_request_hash(self.PROVIDER, params)

        if not no_cache:
            cached_response = cache_get(
                self.conn,
                request_hash,
                now,
            )

            if cached_response is not None:
                log_provider_call(
                    self.conn,
                    trip_id=trip_id,
                    provider=self.PROVIDER,
                    endpoint=self.ENDPOINT,
                    request_hash=request_hash,
                    http_status=200,
                    from_cache=True,
                    counts_against_quota=False,
                    duration_ms=0,
                )
                return cached_response

        if searches_used_this_month(self.conn, now) >= self.MAX_MONTHLY_SEARCHES:
            message = redact("SerpApi monthly search quota of 250 has been exhausted.")
            raise QuotaExceeded(message)

        request_params = dict(params)
        request_params["api_key"] = self.api_key

        retry_delays = (1, 3)

        for attempt in range(3):
            started = time.monotonic()

            try:
                response = await self.http.get(
                    self.ENDPOINT,
                    params=request_params,
                    timeout=self.TIMEOUT_SECONDS,
                )
                response.raise_for_status()
                result = response.json()

                if not isinstance(result, dict):
                    raise ProviderError(
                        redact("SerpApi returned an invalid response format.")
                    )

                duration_ms = int((time.monotonic() - started) * 1000)

                cache_put(
                    self.conn,
                    request_hash,
                    self.PROVIDER,
                    params,
                    result,
                    ttl_minutes,
                    datetime.now(timezone.utc),
                )

                log_provider_call(
                    self.conn,
                    trip_id=trip_id,
                    provider=self.PROVIDER,
                    endpoint=self.ENDPOINT,
                    request_hash=request_hash,
                    http_status=response.status_code,
                    from_cache=False,
                    counts_against_quota=True,
                    duration_ms=duration_ms,
                )

                return result

            except httpx.TimeoutException as exc:
                duration_ms = int((time.monotonic() - started) * 1000)
                error_message = redact(str(exc) or "SerpApi request timed out.")

                log_provider_call(
                    self.conn,
                    trip_id=trip_id,
                    provider=self.PROVIDER,
                    endpoint=self.ENDPOINT,
                    request_hash=request_hash,
                    http_status=None,
                    from_cache=False,
                    counts_against_quota=True,
                    duration_ms=duration_ms,
                    error_message=error_message,
                )

                if attempt < 2:
                    await asyncio.sleep(retry_delays[attempt])
                    continue

                raise ProviderError(
                    redact(f"SerpApi request failed after 3 attempts: {error_message}")
                ) from None

            except Exception as exc:
                duration_ms = int((time.monotonic() - started) * 1000)
                error_message = redact(str(exc) or "SerpApi request failed.")

                log_provider_call(
                    self.conn,
                    trip_id=trip_id,
                    provider=self.PROVIDER,
                    endpoint=self.ENDPOINT,
                    request_hash=request_hash,
                    http_status=getattr(
                        getattr(exc, "response", None),
                        "status_code",
                        None,
                    ),
                    from_cache=False,
                    counts_against_quota=True,
                    duration_ms=duration_ms,
                    error_message=error_message,
                )

                raise ProviderError(redact(error_message)) from None
