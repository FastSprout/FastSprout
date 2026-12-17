import asyncio
import builtins
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from typing import Annotated

import pytest
from fastapi import BackgroundTasks
from fastapi import Depends as FastAPIDepends
from httpx import ASGITransport, AsyncClient
from pydantic_settings import BaseSettings

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.asyncio
async def test_sync_action_runs_in_worker_with_both_dependency_types() -> None:
    loop_thread = threading.get_ident()

    async def resource() -> int:
        return 2

    def token() -> int:
        return 3

    @rest.query
    def exposed_calculate(
        native: Annotated[int, FastAPIDepends(token)],
        value: int = Depends(resource),
    ) -> int:
        assert threading.get_ident() != loop_thread
        return native + value

    class Public(Facade):
        calculate: Callable[..., int] = exposed_calculate

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        result = await client.get("/api/public/v0/calculate")

    assert result.status_code == 200
    assert result.json() == 5


@pytest.mark.asyncio
async def test_sync_action_direct_call_and_module_lifecycle() -> None:
    def resource() -> int:
        return 2

    @rest.query
    def exposed_calculate(value: int = Depends(resource)) -> int:
        return value + 1

    class Public(Facade):
        calculate: Callable[..., int] = exposed_calculate

    async with Module(Public) as facade:
        action = facade.calculate
        result = action()

    assert result == 3
    with pytest.raises(FastSproutError, match="closed"):
        action()


@pytest.mark.asyncio
async def test_sync_service_method_is_exposed_without_method_decorator() -> (
    None
):
    class ItemSchema(BaseSchema):
        value: int

    @rest
    class CatalogService:
        # Exercise the implicit synchronous action wrapper.
        # pylint: disable-next=missing-action-decorator
        def list(self) -> builtins.list[ItemSchema]:
            return [ItemSchema(value=1), ItemSchema(value=2)]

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
        result = await client.post("/api/public/v0/catalog")

    assert result.status_code == 200
    assert result.json() == [{"value": 1}, {"value": 2}]


@pytest.mark.asyncio
async def test_sync_action_dependency_uses_request_arguments_and_closes_after_background() -> (
    None
):
    events: list[str] = []

    async def resource(item_id: int) -> AsyncIterator[int]:
        events.append("open")
        try:
            yield item_id * 2
        finally:
            events.append("close")

    @rest.get("/items/{item_id}")
    def exposed_item(
        item_id: int,
        background_tasks: BackgroundTasks,
        value: int = Depends(resource),
    ) -> int:
        background_tasks.add_task(events.append, "background")
        return value

    class Public(Facade):
        item: Callable[..., int] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        result = await client.get("/api/public/v0/items/4")

    assert result.status_code == 200
    assert result.json() == 8
    assert events == ["open", "background", "close"]


@pytest.mark.asyncio
async def test_standalone_sync_action_allows_other_requests_while_running() -> (
    None
):
    loop = asyncio.get_running_loop()
    entered = asyncio.Event()
    released = threading.Event()

    def native() -> int:
        return 2

    async def resource() -> int:
        return 3

    @rest.query
    def list_items(
        limit: Annotated[int, FastAPIDepends(native)],
        value: int = Depends(resource),
    ) -> list[int]:
        loop.call_soon_threadsafe(entered.set)
        assert released.wait(3), "the other HTTP request could not finish"
        return [limit, value]

    @rest.query
    async def exposed_health() -> bool:
        return True

    class Public(Facade):
        items = staticmethod(list_items)

        health: Callable[..., Awaitable[bool]] = exposed_health

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.dependency_overrides[native] = lambda: 7

    async with TestRest(app) as client:
        pending = asyncio.create_task(client.get("/api/public/v0/items"))
        try:
            await asyncio.wait_for(entered.wait(), 3)
            health = await client.get("/api/public/v0/health")
        finally:
            released.set()
            result = await pending

    assert health.status_code == 200 and health.json() is True
    assert result.status_code == 200
    assert result.json() == [7, 3]


@pytest.mark.asyncio
async def test_standalone_sync_action_cannot_outlive_module() -> None:
    @rest.query
    def list_items() -> list[int]:
        return [1, 2]

    class Public(Facade):
        items: Callable[[], list[int]] = staticmethod(list_items)

    async with Module(Public) as facade:
        action = facade.items
        result = action()

    assert result == [1, 2]
    with pytest.raises(FastSproutError, match="closed"):
        action()


@pytest.mark.asyncio
async def test_sync_action_cannot_be_reexported_by_another_module() -> None:
    @rest.query
    def list_items() -> list[int]:
        return [1, 2]

    class Owner(Facade):
        items: Callable[[], list[int]] = staticmethod(list_items)

    async with Module(Owner) as owner:

        class Other(Facade):
            items: Callable[[], list[int]] = owner.items

        with pytest.raises(FastSproutError) as error:
            async with Module(Other):
                pass

    assert "already owned by a module" in str(error.value)


def test_direct_sync_action_rejects_async_dependency() -> None:
    async def resource() -> int:
        return 2

    @rest.query
    def value(number: int = Depends(resource)) -> int:
        return number

    with pytest.raises(FastSproutError) as error:
        value()

    assert "Async dependency needs async" in str(error.value)


def test_direct_sync_action_rejects_yield_dependency() -> None:
    def resource() -> Iterator[int]:
        yield 2

    @rest.query
    def value(number: int = Depends(resource)) -> int:
        return number

    with pytest.raises(FastSproutError) as error:
        value()

    assert "Yield dependencies require an async invocation" in str(error.value)


@pytest.mark.asyncio
async def test_standalone_sync_action_uses_its_module_settings() -> None:
    class Settings(BaseSettings):
        value: int

    @rest.query
    def get_value(settings: Settings = Depends()) -> int:
        return settings.value

    class Public(Facade):
        value: Callable[..., int] = staticmethod(get_value)

    api = Rest()
    api.include(Module(Public, Settings(value=7)))
    app = api.asgi(Boot(api))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        result = await client.get("/api/public/v0/value")

    assert result.json() == 7
