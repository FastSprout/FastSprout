from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import BackgroundTasks, Depends
from httpx import ASGITransport, AsyncClient

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.core import Depends as ActionDepends
from fastsprout.core.depends.stream.worker import STREAM_SOURCE
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.execution import invoke_action
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_separate_actions_in_one_request_have_independent_caches() -> (
    None
):
    # given
    calls = 0

    def resource() -> int:
        nonlocal calls
        calls += 1
        return calls

    @action
    async def independent(value: int = ActionDepends(resource)) -> int:
        return value

    async def native_dependency() -> int:
        return await independent() + await independent()

    @rest.query
    async def exposed_values(
        result: Annotated[int, Depends(native_dependency)],
    ) -> int:
        return result

    class Public(Facade):
        values: Callable[..., Awaitable[int]] = exposed_values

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
        response = await client.get("/api/public/v0/values")

    # then
    assert response.json() == 3
    assert calls == 2


@pytest.mark.asyncio
async def test_returned_stream_dependencies_outlive_background_tasks() -> None:
    # given
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    async def items(value: int) -> AsyncIterator[int]:
        events.append("item")
        yield value

    @rest.query
    async def exposed_values(
        background: BackgroundTasks,
        value: int = ActionDepends(resource),
    ) -> AsyncIterator[int]:
        background.add_task(events.append, "background")
        return items(value)

    class Public(Facade):
        values: Callable[..., Awaitable[AsyncIterator[int]]] = exposed_values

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
        response = await client.get("/api/public/v0/values")

    # then
    assert response.content == b"3\n"
    assert events == ["open", "item", "background", "close"]


@pytest.mark.asyncio
async def test_direct_async_generator_dependencies_outlive_background_tasks() -> (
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
    async def exposed_values(
        background: BackgroundTasks,
        value: int = ActionDepends(resource),
    ) -> AsyncIterator[int]:
        background.add_task(events.append, "background")
        events.append("item")
        yield value

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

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
    assert events == ["open", "item", "background", "close"]


@pytest.mark.asyncio
async def test_static_async_generator_dependencies_outlive_background_tasks() -> (
    None
):
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @rest
    class ValuesService:
        @staticmethod
        @rest.query
        async def read(
            background: BackgroundTasks,
            value: int = ActionDepends(resource),
        ) -> AsyncIterator[int]:
            background.add_task(events.append, "background")
            events.append("item")
            yield value

    class Public(Facade):
        values: ValuesService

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
    assert events == ["open", "item", "background", "close"]


@pytest.mark.asyncio
async def test_async_generator_runs_service_dependencies() -> None:
    events: list[str] = []

    class NumberSchema(BaseSchema):
        value: int

    async def check() -> None:
        events.append("check")

    @rest
    @action(dependencies=[ActionDepends(check)])
    class CatalogService:
        @rest.query
        async def values(self) -> AsyncIterator[NumberSchema]:
            events.append("item")
            yield NumberSchema(value=1)

    class Public(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/catalog")

    assert response.content == b'{"value":1}\n'
    assert events == ["check", "item"]


@pytest.mark.asyncio
async def test_rest_rejects_stream_with_missing_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    @rest.query
    async def exposed_values() -> AsyncIterator[int]:
        yield 1

    monkeypatch.delattr(exposed_values, STREAM_SOURCE)
    with pytest.raises(FastSproutError, match="missing its source"):
        await invoke_action(exposed_values, [], {})
