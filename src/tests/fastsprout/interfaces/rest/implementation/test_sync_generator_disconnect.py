from collections.abc import AsyncIterator, Callable, Iterator
from functools import partial

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.requests import ClientDisconnect
from starlette.types import Message, Receive, Scope, Send

from fastsprout.boot import Boot
from fastsprout.core import Depends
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
async def test_sync_generator_and_dependency_close_on_disconnect() -> None:
    events: list[str] = []
    chunks: list[bytes] = []

    async def resource() -> AsyncIterator[int]:
        try:
            yield 3
        finally:
            events.append("dependency closed")

    @rest.query
    def exposed_values(value: int = Depends(resource)) -> Iterator[int]:
        try:
            yield value
            yield value + 1
        finally:
            events.append("generator closed")

    class Public(Facade):
        values: Callable[..., Iterator[int]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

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
async def test_static_async_generator_and_dependency_close_on_disconnect() -> (
    None
):
    events: list[str] = []
    chunks: list[bytes] = []

    async def resource() -> AsyncIterator[int]:
        try:
            yield 3
        finally:
            events.append("dependency closed")

    @rest
    class ValuesService:
        @staticmethod
        @rest.query
        async def values(value: int = Depends(resource)) -> AsyncIterator[int]:
            try:
                yield value
                yield value + 1
            finally:
                events.append("generator closed")

    class Public(Facade):
        values: ValuesService

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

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
