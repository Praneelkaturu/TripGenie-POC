import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional


def make_request_hash(provider: str, params: dict) -> str:
    clean_params = {
        key: value
        for key, value in params.items()
        if key.lower() != "api_key"
    }

    payload = {
        "provider": provider,
        "params": clean_params,
    }

    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def cache_get(
    conn: sqlite3.Connection,
    request_hash: str,
    now: datetime,
) -> Optional[dict]:
    row = conn.execute(
        """
        SELECT response_json, expires_at
        FROM api_cache
        WHERE request_hash = ?
        """,
        (request_hash,),
    ).fetchone()

    if row is None:
        return None

    expires_at = datetime.fromisoformat(row["expires_at"])

    if expires_at.tzinfo is None and now.tzinfo is not None:
        expires_at = expires_at.replace(tzinfo=now.tzinfo)
    elif expires_at.tzinfo is not None and now.tzinfo is None:
        now = now.replace(tzinfo=expires_at.tzinfo)

    if expires_at <= now:
        return None

    return json.loads(row["response_json"])


def cache_put(
    conn: sqlite3.Connection,
    request_hash: str,
    provider: str,
    params: dict,
    response: dict,
    ttl_minutes: int,
    now: datetime,
) -> None:
    expires_at = now + timedelta(minutes=ttl_minutes)

    clean_params = {
        key: value
        for key, value in params.items()
        if key.lower() != "api_key"
    }

    conn.execute(
        """
        INSERT INTO api_cache (
            request_hash,
            provider,
            params_json,
            response_json,
            fetched_at,
            expires_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(request_hash) DO UPDATE SET
            provider = excluded.provider,
            params_json = excluded.params_json,
            response_json = excluded.response_json,
            fetched_at = excluded.fetched_at,
            expires_at = excluded.expires_at
        """,
        (
            request_hash,
            provider,
            json.dumps(clean_params, sort_keys=True),
            json.dumps(response, sort_keys=True),
            now.isoformat(),
            expires_at.isoformat(),
        ),
    )
    conn.commit()


def log_provider_call(
    conn: sqlite3.Connection,
    *,
    trip_id,
    provider,
    endpoint,
    request_hash,
    http_status,
    from_cache,
    counts_against_quota,
    duration_ms,
    error_message=None,
) -> None:
    now = datetime.now(timezone.utc).isoformat()

    conn.execute(
        """
        INSERT INTO provider_calls (
            trip_id,
            provider,
            endpoint,
            request_hash,
            http_status,
            from_cache,
            counts_against_quota,
            duration_ms,
            called_at,
            error_message
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            trip_id,
            provider,
            endpoint,
            request_hash,
            http_status,
            int(from_cache),
            int(counts_against_quota),
            duration_ms,
            now,
            error_message,
        ),
    )
    conn.commit()


def searches_used_this_month(
    conn: sqlite3.Connection,
    now: datetime,
) -> int:
    month_start = now.replace(
        day=1,
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    ).isoformat()

    return conn.execute(
        """
        SELECT COUNT(*)
        FROM provider_calls
        WHERE counts_against_quota = 1
          AND called_at >= ?
          AND called_at <= ?
        """,
        (month_start, now.isoformat()),
    ).fetchone()[0]


def log_llm_call(
    conn: sqlite3.Connection,
    *,
    trip_id,
    purpose,
    model,
    prompt_chars,
    response_chars,
    duration_ms,
    valid_output,
    retried,
    used_fallback,
) -> None:
    now = datetime.now(timezone.utc).isoformat()

    conn.execute(
        """
        INSERT INTO llm_calls (
            trip_id,
            purpose,
            model,
            prompt_chars,
            response_chars,
            duration_ms,
            valid_output,
            retried,
            used_fallback,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            trip_id,
            purpose,
            model,
            prompt_chars,
            response_chars,
            duration_ms,
            int(valid_output),
            int(retried),
            int(used_fallback),
            now,
        ),
    )
    conn.commit()
