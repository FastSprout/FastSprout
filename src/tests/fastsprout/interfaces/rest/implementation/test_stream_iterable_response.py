from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import nullcontext
from functools import partial

import pytest
from anyio import CancelScope
from fastapi.responses import StreamingResponse
from httpx import ASGITransport, AsyncClient
from starlette.background import BackgroundTask
from starlette.requests import ClientDisconnect
from starlette.types import Message, Receive, Scope, Send

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

from .test_stream_response import disconnect


async def fail_start(message: Message) -> None:
    raise OSError("client disconnected before response")


class BackgroundBody:
    sent = False
    closed = False

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.scope = CancelScope()

    def __aiter__(self) -> "BackgroundBody":
        return self

    async def __anext__(self) -> str:
        if self.sent:
            raise StopAsyncIteration
        self.sent = True
        self.scope.__enter__()
        return "data"

    async def aclose(self) -> None:
        self.scope.__exit__(None, None, None)
        self.closed = True
        self.events.append("closed")


def background(body: BackgroundBody, fail: bool) -> None:
    body.events.append("closed" if body.closed else "open")
    if fail:
        raise RuntimeError("background failed")


@pytest.mark.asyncio
@pytest.mark.parametrize("fail", [False, True])
@pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
async def test_returned_iterator_stays_open_for_background_work(
    fail: bool,
    spec_version: str,
) -> None:
    # given
    events: list[str] = []
    body = BackgroundBody(events)

    @rest.query
    async def open_stream() -> StreamingResponse:
        return StreamingResponse(
            body, background=BackgroundTask(background, body, fail)
        )

    class Public(Facade):
        stream: Callable[[], Awaitable[StreamingResponse]] = open_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": spec_version}
        await app(scope, receive, send)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        with (
            pytest.raises(RuntimeError, match="background failed")
            if fail
            else nullcontext()
        ):
            response = await client.get("/api/public/v0/stream")

    # then
    if not fail:
        assert response.text == "data"
    assert events == ["open", "closed"]


@pytest.mark.asyncio
@pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
async def test_returned_async_iterable_closes_iterator_on_disconnect(
    spec_version: str,
) -> None:
    # given
    events: list[str] = []

    class Body:
        async def __aiter__(self) -> AsyncIterator[str]:
            with CancelScope():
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

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": spec_version}
        await app(scope, receive, partial(disconnect, send))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        with pytest.raises(
            (ClientDisconnect, OSError, ExceptionGroup)
        ) as error:
            await client.get("/api/public/v0/stream")
        if isinstance(error.value, ExceptionGroup):
            assert all(
                isinstance(item, OSError) for item in error.value.exceptions
            )
        assert events == ["closed"]


@pytest.mark.asyncio
@pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
async def test_returned_closeable_iterable_closes_its_distinct_iterator(
    spec_version: str,
) -> None:
    # given
    events: list[str] = []

    class Body:
        async def __aiter__(self) -> AsyncIterator[str]:
            try:
                yield "data"
            finally:
                events.append("iterator closed")

        async def aclose(self) -> None:
            events.append("body closed")

    @rest.query
    async def open_stream() -> StreamingResponse:
        return StreamingResponse(Body())

    class Public(Facade):
        stream: Callable[[], Awaitable[StreamingResponse]] = open_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": spec_version}
        await app(scope, receive, partial(disconnect, send))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        with pytest.raises((ClientDisconnect, OSError, ExceptionGroup)):
            await client.get("/api/public/v0/stream")

    # then
    assert events == ["iterator closed", "body closed"]


@pytest.mark.asyncio
async def test_returned_iterable_closes_if_response_start_fails() -> None:
    # given
    events: list[str] = []

    class Body:
        async def __aiter__(self) -> AsyncIterator[str]:
            yield "data"

        async def aclose(self) -> None:
            events.append("closed")

    @rest.query
    async def open_stream() -> StreamingResponse:
        return StreamingResponse(Body())

    class Public(Facade):
        stream: Callable[[], Awaitable[StreamingResponse]] = open_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": "2.4"}
        await app(scope, receive, fail_start)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        with pytest.raises(ClientDisconnect):
            await client.get("/api/public/v0/stream")

    # then
    assert events == ["closed"]


@pytest.mark.asyncio
@pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
async def test_returned_iterable_closes_if_iterator_creation_fails(
    spec_version: str,
) -> None:
    # given
    events: list[str] = []

    class Body:
        def __aiter__(self) -> AsyncIterator[str]:
            raise ValueError("cannot iterate")

        async def aclose(self) -> None:
            events.append("closed")

    @rest.query
    async def open_stream() -> StreamingResponse:
        return StreamingResponse(Body())

    class Public(Facade):
        stream: Callable[[], Awaitable[StreamingResponse]] = open_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": spec_version}
        await app(scope, receive, send)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        with pytest.raises(ValueError, match="cannot iterate"):
            await client.get("/api/public/v0/stream")

    # then
    assert events == ["closed"]
