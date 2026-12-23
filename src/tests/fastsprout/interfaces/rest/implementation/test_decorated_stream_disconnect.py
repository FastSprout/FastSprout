from asyncio import current_task
from collections.abc import AsyncIterator, Callable
from functools import partial, wraps

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.requests import ClientDisconnect
from starlette.types import Message, Receive, Scope, Send

from fastsprout.boot import Boot
from fastsprout.core import Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


def trace[**P](
    events: list[str], function: Callable[P, AsyncIterator[int]]
) -> Callable[P, AsyncIterator[int]]:
    @wraps(function)
    async def wrapped(*args: P.args, **kwargs: P.kwargs) -> AsyncIterator[int]:
        try:
            async for value in function(*args, **kwargs):
                yield value
        finally:
            events.append("decorator closed")

    return wrapped


async def disconnect(chunks: list[bytes], send: Send, message: Message) -> None:
    if message["type"] == "http.response.body" and message.get("more_body"):
        chunks.append(message["body"])
        raise OSError("client disconnected")
    await send(message)


@pytest.mark.asyncio
async def test_decorated_generator_closes_on_disconnect() -> None:
    events: list[str] = []
    tasks: list[object] = []

    async def resource() -> AsyncIterator[int]:
        tasks.append(current_task())
        try:
            yield 3
        finally:
            events.append("dependency closed")
            tasks.append(current_task())

    @partial(trace, events)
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
        await app(scope, receive, partial(disconnect, chunks, send))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        with pytest.raises(ClientDisconnect):
            await client.get("/api/public/v0/values")

    assert chunks == [b"3\n"]
    assert events == [
        "decorator closed",
        "generator closed",
        "dependency closed",
    ]
    assert tasks[0] is tasks[1]
