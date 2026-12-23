from asyncio import gather
from collections.abc import AsyncIterator, Awaitable, Callable
from contextvars import ContextVar

import pytest
from anyio import Event
from fastapi import FastAPI, Request
from fastapi.responses import Response, StreamingResponse
from httpx import ASGITransport, AsyncClient
from starlette.background import BackgroundTask
from starlette.routing import Mount
from starlette.types import Receive, Scope, Send

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

from .fixtures import (
    Body,
    CloseableBody,
    NamedBody,
    PartialResponse,
    consume,
    generator_body,
    partial_body,
    request,
)


@pytest.mark.asyncio
async def test_returned_generator_context_matches_fastapi() -> None:
    state: ContextVar[str] = ContextVar("body_state", default="unset")
    events: list[str] = []

    async def record() -> None:
        events.append(state.get())

    async def response() -> StreamingResponse:
        return StreamingResponse(
            generator_body(state), background=BackgroundTask(record)
        )

    native = FastAPI()
    native.get("/stream")(response)

    @rest.query
    async def exposed_stream() -> StreamingResponse:
        return await response()

    class Public(Facade):
        stream: Callable[..., Awaitable[StreamingResponse]] = exposed_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    await request(native, "/stream", "2.4")
    state.set("unset")
    await request(app, "/api/public/v0/stream", "2.4")
    assert events == ["stream", "stream"]


@pytest.mark.asyncio
@pytest.mark.parametrize("body_type", [Body, CloseableBody])
@pytest.mark.parametrize(
    "spec_version",
    [
        "2.3",
        "2.4",
    ],
)
async def test_returned_iterator_context_matches_fastapi(
    spec_version: str, body_type: type[Body]
) -> None:
    state: ContextVar[str] = ContextVar("body_state", default="unset")
    events: list[str] = []

    async def record() -> None:
        events.append(state.get())

    async def response() -> StreamingResponse:
        return StreamingResponse(
            body_type(state), background=BackgroundTask(record)
        )

    native = FastAPI()
    native.get("/stream")(response)

    @rest.query
    async def exposed_stream() -> StreamingResponse:
        return await response()

    class Public(Facade):
        stream: Callable[..., Awaitable[StreamingResponse]] = exposed_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    await request(native, "/stream", spec_version)
    state.set("unset")
    await request(app, "/api/public/v0/stream", spec_version)
    assert events[0] == events[1]


@pytest.mark.asyncio
async def test_concurrent_iterators_keep_their_own_context() -> None:
    state: ContextVar[str] = ContextVar("body_state", default="unset")
    observed: dict[str, str] = {}

    async def record(value: str) -> None:
        observed[value] = state.get()

    @rest.query
    async def exposed_stream(value: str) -> StreamingResponse:
        return StreamingResponse(
            NamedBody(state, value),
            background=BackgroundTask(record, value),
        )

    class Public(Facade):
        stream: Callable[..., Awaitable[StreamingResponse]] = exposed_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": "2.4"}
        await app(scope, receive, send)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        first, second = await gather(
            client.get("/api/public/v0/stream/first"),
            client.get("/api/public/v0/stream/second"),
        )
    assert (first.text, second.text) == ("first", "second")
    assert observed == {"first": "first", "second": "second"}


@pytest.mark.asyncio
@pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
async def test_custom_stream_response_keeps_body_for_background(
    spec_version: str,
) -> None:
    events: list[str] = []

    async def response() -> StreamingResponse:
        iterator = partial_body(events, spec_version == "2.4")
        return PartialResponse(
            iterator, background=BackgroundTask(consume, iterator, events)
        )

    native = FastAPI()
    native.get("/stream")(response)

    @rest.query
    async def exposed_stream() -> StreamingResponse:
        return await response()

    class Public(Facade):
        stream: Callable[..., Awaitable[StreamingResponse]] = exposed_stream

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    await request(native, "/stream", spec_version)
    assert events == ["more", "closed"]
    events.clear()
    await request(app, "/api/public/v0/stream", spec_version)
    assert events == ["more", "closed"]


@pytest.mark.asyncio
async def test_parent_middleware_keeps_app_and_route_during_stream() -> None:
    released = Event()

    async def stream(request: Request, item: int) -> StreamingResponse:
        async def chunks() -> AsyncIterator[bytes]:
            await released.wait()
            assert request.app is expected[request.url.path]
            assert request.state.owner == "parent"
            assert request.state.response_started
            yield str(item).encode()

        request.state.seen = item
        return StreamingResponse(chunks())

    class Public(Facade):
        item = rest.get("/item/{item}")(stream)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.get("/native/{item}")(stream)

    @app.middleware("http")
    async def middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request.state.owner = "parent"
        response = await call_next(request)
        response.headers["x-root-app"] = str(request.app is app)
        response.headers["x-route"] = request.scope["route"].path
        response.headers["x-item"] = str(request.path_params["item"])
        response.headers["x-seen"] = str(request.state.seen)
        request.state.response_started = True
        released.set()
        return response

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        mount = next(route for route in app.routes if isinstance(route, Mount))
        expected = {"/native/42": app, "/api/public/v0/item/42": mount.app}
        native = await client.get("/native/42")
        released = Event()
        generated = await client.get("/api/public/v0/item/42")

    assert generated.text == native.text == "42"
    for name, value in (
        ("x-root-app", "True"),
        ("x-item", "42"),
        ("x-seen", "42"),
    ):
        assert generated.headers[name] == native.headers[name] == value
    assert native.headers["x-route"] == "/native/{item}"
    assert generated.headers["x-route"] == "/item/{item}"
