import asyncio
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from core.llm_client import LLMClient, numbers_are_grounded


class SampleResponse(BaseModel):
    summary: str


def fake_response(content):
    return SimpleNamespace(
        message=SimpleNamespace(content=content),
        prompt_eval_count=10,
        eval_count=5,
    )


@pytest.mark.asyncio
async def test_generate_json_returns_valid_response():
    client = LLMClient(
        host="http://localhost:11434",
        model="qwen3.5:4b",
    )

    async def fake_chat(**kwargs):
        return fake_response('{"summary": "Trip to Bangkok costs 20000 INR"}')

    client.client.chat = fake_chat

    result = await client.generate_json(
        purpose="trip summary",
        system_prompt="Summarize the trip.",
        facts={"destination": "Bangkok", "price": 20000},
        schema=SampleResponse,
    )

    assert isinstance(result, SampleResponse)
    assert result.summary == "Trip to Bangkok costs 20000 INR"


@pytest.mark.asyncio
async def test_bad_json_retried_once_then_returns_none():
    client = LLMClient(
        host="http://localhost:11434",
        model="qwen3.5:4b",
    )

    calls = 0

    async def fake_chat(**kwargs):
        nonlocal calls
        calls += 1
        return fake_response("not valid json")

    client.client.chat = fake_chat

    result = await client.generate_json(
        purpose="trip summary",
        system_prompt="Summarize the trip.",
        facts={"destination": "Bangkok"},
        schema=SampleResponse,
    )

    assert result is None
    assert calls == 2


@pytest.mark.asyncio
async def test_ungrounded_number_is_rejected():
    client = LLMClient(
        host="http://localhost:11434",
        model="qwen3.5:4b",
    )

    calls = 0

    async def fake_chat(**kwargs):
        nonlocal calls
        calls += 1
        return fake_response('{"summary": "Price is 99999 INR"}')

    client.client.chat = fake_chat

    result = await client.generate_json(
        purpose="trip summary",
        system_prompt="Summarize the trip.",
        facts={"price": 20000},
        schema=SampleResponse,
    )

    assert result is None
    assert calls == 2


@pytest.mark.asyncio
async def test_concurrent_calls_run_sequentially():
    client = LLMClient(
        host="http://localhost:11434",
        model="qwen3.5:4b",
    )

    active_calls = 0
    maximum_active_calls = 0

    async def fake_chat(**kwargs):
        nonlocal active_calls, maximum_active_calls

        active_calls += 1
        maximum_active_calls = max(
            maximum_active_calls,
            active_calls,
        )

        await asyncio.sleep(0.05)

        active_calls -= 1

        return fake_response('{"summary": "Bangkok"}')

    client.client.chat = fake_chat

    first, second = await asyncio.gather(
        client.generate_json(
            purpose="first",
            system_prompt="Summarize.",
            facts={"destination": "Bangkok"},
            schema=SampleResponse,
        ),
        client.generate_json(
            purpose="second",
            system_prompt="Summarize.",
            facts={"destination": "Bangkok"},
            schema=SampleResponse,
        ),
    )

    assert isinstance(first, SampleResponse)
    assert isinstance(second, SampleResponse)
    assert maximum_active_calls == 1


def test_numbers_are_grounded():
    assert numbers_are_grounded(
        "Flight costs 20000 INR",
        {"flight_price": 20000},
    )


def test_numbers_are_not_grounded():
    assert not numbers_are_grounded(
        "Flight costs 99999 INR",
        {"flight_price": 20000},
    )
@pytest.mark.asyncio
async def test_warm_up_sends_tiny_request():
    client = LLMClient(
        host="http://localhost:11434",
        model="qwen3.5:4b",
    )

    captured = {}

    async def fake_chat(**kwargs):
        captured.update(kwargs)
        return fake_response("OK")

    client.client.chat = fake_chat

    await client.warm_up()

    assert captured["model"] == "qwen3.5:4b"
    assert captured["keep_alive"] == "30m"
    assert captured["think"] is False


@pytest.mark.asyncio
async def test_stream_text_yields_chunks():
    client = LLMClient(
        host="http://localhost:11434",
        model="qwen3.5:4b",
    )

    async def fake_stream():
        yield fake_response("Hello ")
        yield fake_response("TripGenie")

    async def fake_chat(**kwargs):
        assert kwargs["stream"] is True
        return fake_stream()

    client.client.chat = fake_chat

    chunks = [
        chunk
        async for chunk in client.stream_text(
            purpose="greeting",
            system_prompt="Say hello.",
            facts={"name": "TripGenie"},
        )
    ]

    assert chunks == ["Hello ", "TripGenie"]


@pytest.mark.asyncio
async def test_generate_json_logs_database_call():
    from storage.database import connect, init_db

    conn = connect(":memory:")
    init_db(conn)

    client = LLMClient(
        host="http://localhost:11434",
        model="qwen3.5:4b",
        conn=conn,
    )

    async def fake_chat(**kwargs):
        return fake_response('{"summary": "Bangkok"}')

    client.client.chat = fake_chat

    result = await client.generate_json(
        purpose="trip summary",
        system_prompt="Summarize the trip.",
        facts={"destination": "Bangkok"},
        schema=SampleResponse,
    )

    row = conn.execute(
        "SELECT model, prompt_tokens, completion_tokens FROM llm_calls"
    ).fetchone()

    assert isinstance(result, SampleResponse)
    assert row["model"] == "qwen3.5:4b"
    assert row["prompt_tokens"] == 10
    assert row["completion_tokens"] == 5

    conn.close()
@pytest.mark.asyncio
async def test_generate_json_timeout_returns_none_without_retry(monkeypatch):
    import core.llm_client as llm_module

    monkeypatch.setattr(llm_module, "LLM_TIMEOUT_S", 0.01)

    client = LLMClient(
        host="http://localhost:11434",
        model="qwen3.5:4b",
    )

    calls = 0

    async def fake_chat(**kwargs):
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.1)
        return fake_response('{"summary": "Bangkok"}')

    client.client.chat = fake_chat

    result = await client.generate_json(
        purpose="trip summary",
        system_prompt="Summarize.",
        facts={"destination": "Bangkok"},
        schema=SampleResponse,
    )

    assert result is None
    assert calls == 1


@pytest.mark.asyncio
async def test_stream_text_timeout_covers_full_stream(monkeypatch):
    import core.llm_client as llm_module

    monkeypatch.setattr(llm_module, "LLM_TIMEOUT_S", 0.05)

    client = LLMClient(
        host="http://localhost:11434",
        model="qwen3.5:4b",
    )

    async def fake_stream():
        yield fake_response("Started")
        await asyncio.sleep(0.2)
        yield fake_response("Finished")

    async def fake_chat(**kwargs):
        return fake_stream()

    client.client.chat = fake_chat

    with pytest.raises(TimeoutError):
        async for _ in client.stream_text(
            purpose="timeout test",
            system_prompt="Test streaming.",
            facts={},
        ):
            pass


@pytest.mark.asyncio
async def test_warm_up_logs_database_call():
    from storage.database import connect, init_db

    conn = connect(":memory:")
    init_db(conn)

    client = LLMClient(
        host="http://localhost:11434",
        model="qwen3.5:4b",
        conn=conn,
    )

    async def fake_chat(**kwargs):
        return fake_response("OK")

    client.client.chat = fake_chat

    await client.warm_up()

    row = conn.execute(
        "SELECT model, prompt_tokens, completion_tokens FROM llm_calls"
    ).fetchone()

    assert row["model"] == "qwen3.5:4b"
    assert row["prompt_tokens"] == 10
    assert row["completion_tokens"] == 5

    conn.close()


@pytest.mark.asyncio
async def test_stream_text_logs_completed_database_call():
    from storage.database import connect, init_db

    conn = connect(":memory:")
    init_db(conn)

    client = LLMClient(
        host="http://localhost:11434",
        model="qwen3.5:4b",
        conn=conn,
    )

    async def fake_stream():
        yield fake_response("Hello ")
        yield fake_response("TripGenie")

    async def fake_chat(**kwargs):
        return fake_stream()

    client.client.chat = fake_chat

    chunks = [
        chunk
        async for chunk in client.stream_text(
            purpose="greeting",
            system_prompt="Say hello.",
            facts={"name": "TripGenie"},
        )
    ]

    row = conn.execute(
        "SELECT model, prompt_tokens, completion_tokens FROM llm_calls"
    ).fetchone()

    assert chunks == ["Hello ", "TripGenie"]
    assert row["model"] == "qwen3.5:4b"
    assert row["prompt_tokens"] == 10
    assert row["completion_tokens"] == 5

    conn.close()
