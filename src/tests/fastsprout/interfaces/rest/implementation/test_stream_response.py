from asyncio import CancelledError, Event, wait_for
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

import pytest
from anyio import create_task_group, sleep
from fastapi import BackgroundTasks, FastAPI
from fastapi.responses import FileResponse, Response, StreamingResponse
from httpx import ASGITransport, AsyncClient
from starlette.requests import ClientDisconnect
from starlette.types import Message, Receive, Scope, Send

import fastsprout.interfaces.rest.implementation.stream as stream
from fastsprout.boot import Boot
from fastsprout.core import Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class CustomBody:
    sent = False

    def __init__(self, value: int, events: list[str]) -> None:
        self.value = value
        self.events = events

    def __aiter__(self) -> "CustomBody":
        return self

    async def __anext__(self) -> str:
        if self.sent:
            raise StopAsyncIteration
        self.sent = True
        self.events.append("item")
        return str(self.value)

    async def aclose(self) -> None:
        self.events.append("body closed")


async def body(value: int, events: list[str]) -> AsyncIterator[str]:
    try:
        events.append("item")
        yield str(value)
    finally:
        await sleep(0)
        events.append("body closed")


def untyped_action(
    events: list[str], resource: Callable[[], AsyncIterator[int]]
) -> Callable[[], Awaitable[StreamingResponse]]:
    async def loose(value: int = Depends(resource)) -> StreamingResponse:
        return StreamingResponse(body(value, events))

    loose.__annotations__.pop("return")
    return loose


def make_resource(events: list[str]) -> Callable[[], AsyncIterator[int]]:
    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        except CancelledError:
            events.append("cancelled")
            raise
        finally:
            await sleep(0)
            events.append("close")

    return resource


@pytest.fixture
def response_app() -> tuple[FastAPI, list[str]]:
    events: list[str] = []
    resource = make_resource(events)

    @rest.query
    async def exposed_values(
        value: int = Depends(resource),
    ) -> StreamingResponse:
        return StreamingResponse(body(value, events))

    @rest.query
    async def exposed_generic(value: int = Depends(resource)) -> Response:
        return StreamingResponse(body(value, events))

    @rest.query
    async def exposed_custom(value: int = Depends(resource)) -> Response:
        return StreamingResponse(CustomBody(value, events))

    class Public(Facade):
        untyped = rest.query(untyped_action(events, resource))

        values: Callable[..., Awaitable[StreamingResponse]] = exposed_values

        generic: Callable[..., Awaitable[Response]] = exposed_generic

        custom: Callable[..., Awaitable[Response]] = exposed_custom

    api = Rest()
    api.include(Module(Public))
    return api.asgi(Boot(api)), events


async def disconnect(send: Send, message: Message) -> None:
    if message["type"] == "http.response.body" and message.get("more_body"):
        raise OSError("client disconnected")
    await send(message)


async def stall(ready: Event, send: Send, message: Message) -> None:
    if message["type"] == "http.response.body" and message.get("more_body"):
        ready.set()
        await Event().wait()
    await send(message)


@pytest.mark.asyncio
async def test_response_cleanup_can_suppress_an_error() -> None:
    events: list[str] = []

    @asynccontextmanager
    async def resource() -> AsyncIterator[None]:
        try:
            yield
        except ValueError:
            events.append("suppressed")

    async with stream.shielded_resources() as exits:
        await exits.enter_async_context(resource())
        raise ValueError("response failed")

    assert events == ["suppressed"]


@pytest.mark.asyncio
async def test_returned_stream_closes_under_anyio_cancellation(
    response_app: tuple[FastAPI, list[str]],
) -> None:
    app, events = response_app
    ready = Event()

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": "2.4"}
        await app(scope, receive, partial(stall, ready, send))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
        create_task_group() as tasks,
    ):
        tasks.start_soon(client.get, "/api/public/v0/values")
        await wait_for(ready.wait(), timeout=5)
        tasks.cancel_scope.cancel()

    assert events == ["open", "item", "body closed", "cancelled", "close"]


@pytest.mark.asyncio
async def test_returned_stream_keeps_dependencies(
    response_app: tuple[FastAPI, list[str]],
) -> None:
    # given
    app, events = response_app

    # when
    async with TestRest(app) as client:
        response = await client.get("/api/public/v0/values")
        generic = await client.get("/api/public/v0/generic")
        custom = await client.get("/api/public/v0/custom")
        untyped = await client.get("/api/public/v0/untyped")

    # then
    assert response.text == generic.text == custom.text == untyped.text == "3"
    assert events == ["open", "item", "body closed", "close"] * 4


@pytest.mark.asyncio
async def test_response_or_data_keeps_stream_dependencies_through_background() -> (
    None
):
    events: list[str] = []
    resource = make_resource(events)

    @rest.query
    async def exposed_values(
        background: BackgroundTasks,
        stream: bool = False,
        value: int = Depends(resource),
    ) -> Response | dict[str, int]:
        if stream:
            background.add_task(events.append, "background")
            return StreamingResponse(body(value, events))
        return {"value": value}

    class Public(Facade):
        values: Callable[..., Awaitable[Response | dict[str, int]]] = (
            exposed_values
        )

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with TestRest(app) as client:
        data = await client.get("/api/public/v0/values")
        streamed = await client.get(
            "/api/public/v0/values", params={"stream": "true"}
        )

    assert data.json() == {"value": 3}
    assert streamed.text == "3"
    assert events == [
        "open",
        "close",
        "open",
        "item",
        "body closed",
        "background",
        "close",
    ]


@pytest.mark.asyncio
async def test_file_response_keeps_action_dependency_until_sent(
    tmp_path: Path,
) -> None:
    # given
    async def resource() -> AsyncIterator[Path]:
        path = tmp_path / "document.txt"
        path.write_text("fastsprout")
        try:
            yield path
        finally:
            path.unlink()

    @rest.query
    async def exposed_document(path: Path = Depends(resource)) -> FileResponse:
        return FileResponse(path)

    class Public(Facade):
        document: Callable[..., Awaitable[FileResponse]] = exposed_document

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        response = await client.get(
            "/api/public/v0/document", headers={"range": "bytes=0-3"}
        )

    # then
    assert response.status_code == 206
    assert response.content == b"fast"
    assert response.headers["content-range"] == "bytes 0-3/10"
    assert not (tmp_path / "document.txt").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["values", "custom", "untyped"])
async def test_returned_stream_releases_on_disconnect(
    response_app: tuple[FastAPI, list[str]],
    path: str,
) -> None:
    # given
    app, events = response_app

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": "2.4"}
        await app(scope, receive, partial(disconnect, send))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        with pytest.raises(ClientDisconnect):
            await client.get(f"/api/public/v0/{path}")

    # then
    assert events == ["open", "item", "body closed", "close"]
