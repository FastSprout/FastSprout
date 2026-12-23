from collections.abc import AsyncIterator, Awaitable, Callable, Iterator

import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.sse import ServerSentEvent
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel
from starlette.requests import ClientDisconnect
from starlette.types import Message, Receive, Scope, Send

from fastsprout.boot import Boot
from fastsprout.core import Depends, FastSproutError
from fastsprout.core.action import IteratorTriggerActionable
from fastsprout.core.types.schema import Schema
from fastsprout.interfaces.rest import (
    EventSourceResponse,
    Rest,
    ServerSentEventSchema,
    rest,
)
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class Row(BaseModel):
    value: int


async def test_rest_exposes_an_existing_iterator_action() -> None:
    # given
    class Item(BaseModel, Schema):
        value: int

    class Stream(IteratorTriggerActionable[Item]):
        async def __call__(self) -> AsyncIterator[Item]:
            yield Item(value=7)

    class SlottedStream:
        __slots__ = ()

        @rest.get("/slotted-items")
        async def __call__(self) -> AsyncIterator[Item]:
            yield Item(value=8)

    stream = Stream()

    class Catalog(Facade):
        items = rest.get("/items")(stream)
        slotted: IteratorTriggerActionable[Item] = SlottedStream()

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/items")
        slotted = await client.get("/api/catalog/v0/slotted-items")

    # then
    assert Catalog.items is stream
    assert response.status_code == 200
    assert response.content == b'{"value":7}\n'
    assert slotted.status_code == 200
    assert slotted.content == b'{"value":8}\n'


async def items(value: int, events: list[str]) -> AsyncIterator[Row]:
    try:
        for item in (value, value + 1):
            events.append("item")
            yield Row(value=item)
    finally:
        events.append("generator closed")


async def failing_items(value: int, events: list[str]) -> AsyncIterator[Row]:
    try:
        yield Row(value=value)
        raise FastSproutError("stream failed")
    finally:
        events.append("generator closed")


@pytest.fixture
def stream_app() -> tuple[FastAPI, list[str]]:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @rest.query
    async def exposed_rows(
        value: int = Depends(resource),
    ) -> AsyncIterator[Row]:
        return items(value, events)

    @rest.query
    async def exposed_sync_rows() -> Iterator[Row]:
        return (Row(value=value) for value in (1, 2))

    @rest.query
    @rest.get(response_class=EventSourceResponse)
    async def exposed_live_rows(
        value: int = Depends(resource),
    ) -> AsyncIterator[Row]:
        return items(value, events)

    class Catalog(Facade):
        rows: Callable[..., Awaitable[AsyncIterator[Row]]] = exposed_rows

        sync_rows: Callable[..., Awaitable[Iterator[Row]]] = exposed_sync_rows

        live_rows: Callable[..., Awaitable[AsyncIterator[Row]]] = (
            exposed_live_rows
        )

    api = Rest()
    api.include(Module(Catalog))
    return api.asgi(Boot(api)), events


@pytest.mark.asyncio
async def test_streams_use_native_json_lines(
    stream_app: tuple[FastAPI, list[str]],
) -> None:
    # given
    app, events = stream_app

    # when
    async with TestRest(app) as client:
        response = await client.get("/api/catalog/v0/rows")
        sync_response = await client.get("/api/catalog/v0/sync-rows")
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert response.headers["content-type"] == "application/jsonl"
    assert response.content == b'{"value":3}\n{"value":4}\n'
    assert sync_response.content == b'{"value":1}\n{"value":2}\n'
    assert events == ["open", "item", "item", "generator closed", "close"]
    content = schema["paths"]["/rows"]["get"]["responses"]["200"]["content"]
    assert content["application/jsonl"]["itemSchema"] == {
        "$ref": "#/components/schemas/Row"
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "chunk"),
    [("rows", b'{"value":3}\n'), ("live-rows", b'data: {"value":3}\n\n')],
)
async def test_disconnect_closes_generator_and_dependencies(
    stream_app: tuple[FastAPI, list[str]],
    path: str,
    chunk: bytes,
) -> None:
    # given
    app, events = stream_app
    chunks: list[bytes] = []

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        async def deliver(message: Message) -> None:
            if message["type"] == "http.response.body" and message.get(
                "more_body"
            ):
                chunks.append(message["body"])
                raise OSError("client disconnected")
            await send(message)

        scope["asgi"] = {"version": "3.0", "spec_version": "2.4"}
        await app(scope, receive, deliver)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        expected = (
            pytest.RaisesGroup(pytest.RaisesExc(ClientDisconnect))
            if path == "live-rows"
            else pytest.raises(ClientDisconnect)
        )
        with expected:
            await client.get(f"/api/catalog/v0/{path}")

    # then
    assert chunks == [chunk]
    assert events[0:2] == ["open", "item"]
    assert events[-2:] == ["generator closed", "close"]


@pytest.mark.asyncio
async def test_stream_requires_an_iterator(
    stream_app: tuple[FastAPI, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    app, events = stream_app
    monkeypatch.setattr(f"{__name__}.items", lambda *_: Row(value=3))

    # when
    async with TestRest(app) as client:
        with pytest.raises(FastSproutError, match=r"iterator.*Row") as error:
            await client.get("/api/catalog/v0/rows")

    # then
    assert error.type is FastSproutError
    assert events == ["open", "close"]


@pytest.mark.asyncio
async def test_native_sse_and_raw_stream_responses() -> None:
    # given
    async def values() -> AsyncIterator[str]:
        yield "hello"
        yield "world"

    @rest.get(response_class=EventSourceResponse)
    async def exposed_events() -> AsyncIterator[str]:
        return values()

    @rest.get(response_class=StreamingResponse)
    async def exposed_raw() -> AsyncIterator[str]:
        return values()

    class Public(Facade):
        events: Callable[..., Awaitable[AsyncIterator[str]]] = exposed_events

        raw: Callable[..., Awaitable[AsyncIterator[str]]] = exposed_raw

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        events = await client.get("/api/public/v0/events")
        raw = await client.get("/api/public/v0/raw")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert events.headers["content-type"].startswith("text/event-stream")
    assert events.text == 'data: "hello"\n\ndata: "world"\n\n'
    assert raw.text == "helloworld"
    assert (
        "text/event-stream"
        in schema["paths"]["/events"]["get"]["responses"]["200"]["content"]
    )


@pytest.mark.asyncio
async def test_native_sse_preserves_event_metadata() -> None:
    native = ServerSentEvent.model_json_schema()["properties"]

    @rest.get(response_class=EventSourceResponse)
    async def exposed_events() -> AsyncIterator[ServerSentEventSchema]:
        yield ServerSentEventSchema(
            raw_data="hello", event="update", id="42", retry=1000
        )

    class Public(Facade):
        events: Callable[..., AsyncIterator[ServerSentEventSchema]] = (
            exposed_events
        )

    api = Rest()
    api.include(Module(Public))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/public/v0/events")

    assert response.status_code == 200
    assert ServerSentEventSchema.model_json_schema()["properties"] == native
    assert response.headers["content-type"].startswith("text/event-stream")
    assert (
        response.text == "event: update\ndata: hello\nid: 42\nretry: 1000\n\n"
    )


@pytest.mark.asyncio
async def test_stream_failure_closes_resources(
    stream_app: tuple[FastAPI, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    app, events = stream_app
    monkeypatch.setattr(f"{__name__}.items", failing_items)

    # when
    async with TestRest(app) as client:
        with pytest.raises(FastSproutError, match="stream failed") as error:
            await client.get("/api/catalog/v0/rows")

    # then
    assert error.type is FastSproutError
    assert events == ["open", "generator closed", "close"]
