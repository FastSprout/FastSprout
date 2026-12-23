import threading
from collections.abc import AsyncIterator, Callable, Iterator

import pytest
from fastapi import BackgroundTasks
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


def test_standalone_sync_generator_resolves_dependencies() -> None:
    @rest.query
    def values(value: int = Depends(lambda: 3)) -> Iterator[int]:
        yield value

    assert list(values()) == [3]


@pytest.mark.asyncio
async def test_sync_generator_streams_with_async_dependency() -> None:
    events: list[str] = []
    loop_thread = threading.get_ident()

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @rest.query
    def stream_values(value: int = Depends(resource)) -> Iterator[int]:
        try:
            assert threading.get_ident() != loop_thread
            events.append("iterate")
            yield value
        finally:
            events.append("generator closed")

    class Public(Facade):
        values: Callable[[], Iterator[int]] = stream_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/values")

    assert response.status_code == 200
    assert response.content == b"3\n"
    assert events == ["open", "iterate", "generator closed", "close"]


@pytest.mark.asyncio
async def test_sync_generator_dependency_remains_open_for_background_tasks() -> (
    None
):
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @rest.query
    def stream_values(
        background: BackgroundTasks, value: int = Depends(resource)
    ) -> Iterator[int]:
        background.add_task(events.append, "background")
        yield value

    class Public(Facade):
        values: Callable[[BackgroundTasks], Iterator[int]] = stream_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/values")

    assert response.content == b"3\n"
    assert events == ["open", "background", "close"]
