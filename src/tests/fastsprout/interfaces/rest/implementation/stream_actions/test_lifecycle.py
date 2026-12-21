from collections.abc import AsyncIterator, Callable, Iterator
from functools import partial

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.requests import ClientDisconnect
from starlette.types import Message, Receive, Scope, Send

from fastsprout.boot import Boot
from fastsprout.core import Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


async def send_then_disconnect(
    chunks: list[bytes], send: Send, message: Message
) -> None:
    if message["type"] == "http.response.body" and message.get("more_body"):
        chunks.append(message["body"])
        raise OSError("client disconnected")
    await send(message)


@pytest.mark.asyncio
async def test_saved_generator_action_cannot_run_after_module_closes() -> None:
    @rest.query
    async def exposed_values() -> AsyncIterator[int]:
        yield 3

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    async with Module(Public) as public:
        saved = public.values

    with pytest.raises(FastSproutError, match="closed"):
        async for _ in saved():
            pass


async def test_unstarted_streams_reject_closed_module_before_dependencies() -> (
    None
):
    # given
    resolved: list[int] = []

    def value() -> int:
        resolved.append(1)
        return 1

    @rest
    class RowsService:
        @rest.query
        async def asynchronous(
            self, item: int = Depends(value)
        ) -> AsyncIterator[int]:
            yield item

        @rest.query
        def synchronous(self, item: int = Depends(value)) -> Iterator[int]:
            yield item

    class Catalog(Facade):
        rows: RowsService

    # when
    async with Module(Catalog) as catalog:
        asynchronous = catalog.rows.asynchronous()
        synchronous = catalog.rows.synchronous()
        resolved_before_shutdown = resolved.copy()

    # then
    with pytest.raises(FastSproutError, match="activation is closed"):
        await anext(asynchronous)
    with pytest.raises(FastSproutError, match="activation is closed"):
        next(synchronous)
    assert resolved == resolved_before_shutdown


@pytest.mark.asyncio
async def test_module_shutdown_closes_a_suspended_generator_action() -> None:
    events: list[str] = []

    @rest.query
    async def exposed_values() -> AsyncIterator[int]:
        try:
            yield 3
            yield 4
        finally:
            events.append("closed")

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    async with Module(Public) as public:
        stream = public.values()
        assert await anext(stream) == 3

    assert events == ["closed"]
    with pytest.raises(FastSproutError, match="closed"):
        await anext(stream)


@pytest.mark.asyncio
async def test_generator_action_closes_dependencies_on_http_disconnect() -> (
    None
):
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        try:
            yield 3
        finally:
            events.append("dependency closed")

    @rest.query
    async def exposed_values(
        value: int = Depends(resource),
    ) -> AsyncIterator[int]:
        try:
            yield value
            yield value + 1
        finally:
            events.append("generator closed")

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    chunks: list[bytes] = []

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": "2.4"}
        await app(scope, receive, partial(send_then_disconnect, chunks, send))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        with pytest.raises(ClientDisconnect):
            await client.get("/api/public/v0/values")

    assert chunks == [b"3\n"]
    assert events == ["generator closed", "dependency closed"]


@pytest.mark.asyncio
async def test_another_module_cannot_reexport_a_generator_action() -> None:
    @rest.query
    async def exposed_values() -> AsyncIterator[int]:
        yield 3

    class Source(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    async with Module(Source) as source:

        class Consumer(Facade):
            values: Callable[[], AsyncIterator[int]]

            def __init__(self) -> None:
                self.values = source.values

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Consumer):
                pass
