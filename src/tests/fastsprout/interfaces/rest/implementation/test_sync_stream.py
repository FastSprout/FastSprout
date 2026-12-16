from asyncio import CancelledError, Event, create_task, wait_for
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from functools import partial

import pytest
from anyio import create_task_group
from fastapi import BackgroundTasks, FastAPI
from httpx import ASGITransport, AsyncClient
from starlette.requests import ClientDisconnect
from starlette.types import Message, Receive, Scope, Send

from fastsprout.boot import Boot
from fastsprout.core import Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class Rows(Iterator[int]):
    def __init__(self, events: list[str]) -> None:
        self.values = iter([1, 2])
        self.events = events

    def __next__(self) -> int:
        return next(self.values)

    def close(self) -> None:
        self.events.append("closed")


async def send_with_disconnect(send: Send, message: Message) -> None:
    if message["type"] == "http.response.body" and message.get("more_body"):
        raise OSError("client disconnected")
    await send(message)


async def disconnect_transport(
    app: FastAPI, scope: Scope, receive: Receive, send: Send
) -> None:
    scope["asgi"] = {"version": "3.0", "spec_version": "2.4"}
    await app(scope, receive, partial(send_with_disconnect, send))


async def stall_send(ready: Event, send: Send, message: Message) -> None:
    if message["type"] == "http.response.body" and message.get("more_body"):
        ready.set()
        await Event().wait()
    await send(message)


async def stall_transport(
    app: FastAPI, ready: Event, scope: Scope, receive: Receive, send: Send
) -> None:
    scope["asgi"] = {"version": "3.0", "spec_version": "2.4"}
    await app(scope, receive, partial(stall_send, ready, send))


@pytest.mark.asyncio
async def test_sync_action_stream_keeps_dependencies_through_background() -> (
    None
):
    # given
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @rest.query
    def exposed_rows(
        background_tasks: BackgroundTasks,
        value: int = Depends(resource),
    ) -> Iterator[int]:
        background_tasks.add_task(events.append, "background")

        def generate() -> Iterator[int]:
            try:
                yield value
                yield value + 1
            finally:
                events.append("generator closed")

        return generate()

    class Public(Facade):
        rows: Callable[..., Iterator[int]] = exposed_rows

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        result = await client.get("/api/public/v0/rows")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert result.status_code == 200
    assert result.content == b"3\n4\n"
    assert events == ["open", "generator closed", "background", "close"]
    assert (
        schema["paths"]["/rows"]["get"]["responses"]["200"]["content"][
            "application/jsonl"
        ]["itemSchema"]["type"]
        == "integer"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("disconnect", [False, True])
async def test_sync_closeable_iterator_is_closed_after_response(
    disconnect: bool,
) -> None:
    events: list[str] = []

    @rest.query
    async def exposed_rows() -> Iterator[int]:
        return Rows(events)

    class Public(Facade):
        rows: Callable[..., Awaitable[Iterator[int]]] = exposed_rows

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(
                app=partial(disconnect_transport, app) if disconnect else app
            ),
            base_url="http://test",
        ) as client,
    ):
        if disconnect:
            with pytest.raises(ClientDisconnect):
                await client.get("/api/public/v0/rows")
        else:
            response = await client.get("/api/public/v0/rows")
            assert response.content == b"1\n2\n"

    assert events == ["closed"]


@pytest.mark.asyncio
async def test_sync_closeable_iterator_is_closed_on_cancellation() -> None:
    events: list[str] = []
    ready = Event()

    @rest.query
    async def exposed_rows() -> Iterator[int]:
        return Rows(events)

    class Public(Facade):
        rows: Callable[..., Awaitable[Iterator[int]]] = exposed_rows

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=partial(stall_transport, app, ready)),
            base_url="http://test",
        ) as client,
    ):
        request = create_task(client.get("/api/public/v0/rows"))
        await wait_for(ready.wait(), timeout=5)
        request.cancel()
        with pytest.raises(CancelledError):
            await request

    assert events == ["closed"]


@pytest.mark.asyncio
async def test_sync_closeable_iterator_is_closed_in_cancelled_scope() -> None:
    events: list[str] = []
    ready = Event()

    async def resource() -> AsyncIterator[int]:
        try:
            yield 1
        except CancelledError:
            events.append("dependency cancelled")
            raise
        finally:
            events.append("dependency closed")

    @rest.query
    async def exposed_rows(value: int = Depends(resource)) -> Iterator[int]:
        return Rows(events)

    class Public(Facade):
        rows: Callable[..., Awaitable[Iterator[int]]] = exposed_rows

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=partial(stall_transport, app, ready)),
            base_url="http://test",
        ) as client,
        create_task_group() as group,
    ):
        group.start_soon(client.get, "/api/public/v0/rows")
        await wait_for(ready.wait(), timeout=5)
        group.cancel_scope.cancel()

    assert events == ["closed", "dependency cancelled", "dependency closed"]
