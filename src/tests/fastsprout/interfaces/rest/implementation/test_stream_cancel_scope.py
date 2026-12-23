from asyncio import Event, wait_for
from collections.abc import AsyncIterator, Awaitable, Callable
from functools import partial

import pytest
from anyio import (
    CancelScope,
    create_task_group,
    fail_after,
    sleep,
    sleep_forever,
)
from fastapi.responses import StreamingResponse
from httpx import ASGITransport, AsyncClient
from starlette.requests import ClientDisconnect
from starlette.types import Receive, Scope, Send

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

from .test_stream_iterable_response import BackgroundBody
from .test_stream_response import disconnect, stall


@pytest.mark.asyncio
async def test_returned_async_iterable_closes_after_complete_response() -> None:
    events: list[str] = []

    class Body:
        async def __aiter__(self) -> AsyncIterator[str]:
            try:
                yield "data"
            finally:
                events.append("closed")

    @rest.query
    async def open_stream() -> StreamingResponse:
        return StreamingResponse(Body())

    class Public(Facade):
        stream: Callable[[], Awaitable[StreamingResponse]] = open_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/stream")
    assert response.text == "data"
    assert events == ["closed"]


@pytest.mark.asyncio
@pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
async def test_returned_generator_closes_task_bound_scope_on_disconnect(
    spec_version: str,
) -> None:
    events: list[str] = []

    async def body() -> AsyncIterator[str]:
        with CancelScope():
            try:
                yield "data"
            finally:
                events.append("closed")

    @rest.query
    async def open_stream() -> StreamingResponse:
        return StreamingResponse(body())

    class Public(Facade):
        stream: Callable[[], Awaitable[StreamingResponse]] = open_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": spec_version}
        await app(scope, receive, partial(disconnect, send))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        with pytest.raises((ClientDisconnect, OSError, ExceptionGroup)):
            await client.get("/api/public/v0/stream")

    assert events == ["closed"]


@pytest.mark.asyncio
@pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
async def test_returned_generator_closes_task_bound_scope_on_cancellation(
    spec_version: str,
) -> None:
    events: list[str] = []
    ready = Event()

    async def body() -> AsyncIterator[str]:
        with CancelScope():
            try:
                yield "data"
            finally:
                await sleep(0)
                events.append("closed")

    @rest.query
    async def open_stream() -> StreamingResponse:
        return StreamingResponse(body())

    class Public(Facade):
        stream: Callable[[], Awaitable[StreamingResponse]] = open_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": spec_version}
        await app(scope, receive, partial(stall, ready, send))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
        create_task_group() as tasks,
    ):
        tasks.start_soon(client.get, "/api/public/v0/stream")
        await wait_for(ready.wait(), timeout=5)
        tasks.cancel_scope.cancel()

    assert events == ["closed"]


@pytest.mark.asyncio
@pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
async def test_returned_iterator_closes_on_cancellation(
    spec_version: str,
) -> None:
    events: list[str] = []
    ready = Event()

    class Body(BackgroundBody):
        async def aclose(self) -> None:
            await sleep(0)
            await super().aclose()

    @rest.query
    async def open_stream() -> StreamingResponse:
        return StreamingResponse(Body(events))

    class Public(Facade):
        stream: Callable[[], Awaitable[StreamingResponse]] = open_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": spec_version}
        await app(scope, receive, partial(stall, ready, send))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
        create_task_group() as tasks,
    ):
        tasks.start_soon(client.get, "/api/public/v0/stream")
        await wait_for(ready.wait(), timeout=5)
        tasks.cancel_scope.cancel()

    assert events == ["closed"]


@pytest.mark.asyncio
@pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
async def test_returned_generator_releases_scope_on_its_own_timeout(
    spec_version: str,
) -> None:
    events: list[str] = []

    async def body() -> AsyncIterator[str]:
        with fail_after(0.01):
            try:
                yield "data"
                await sleep_forever()
            finally:
                events.append("closed")

    @rest.query
    async def open_stream() -> StreamingResponse:
        return StreamingResponse(body())

    class Public(Facade):
        stream: Callable[[], Awaitable[StreamingResponse]] = open_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": spec_version}
        await app(scope, receive, send)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        expected = TimeoutError if spec_version == "2.3" else ClientDisconnect
        with fail_after(1), pytest.raises(expected) as error:
            await client.get("/api/public/v0/stream")

    assert events == ["closed"]
    if spec_version == "2.4":
        assert isinstance(error.value.__context__, TimeoutError)
