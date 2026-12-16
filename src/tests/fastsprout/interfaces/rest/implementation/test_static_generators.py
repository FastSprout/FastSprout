from collections.abc import AsyncIterator, Callable, Generator, Iterator

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic_settings import BaseSettings

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class NumberSchema(BaseSchema):
    value: int


@pytest.mark.asyncio
async def test_static_async_generators_work_in_both_decorator_orders() -> None:
    @rest
    class CatalogService:
        @rest.query
        @staticmethod
        async def first(
            value: int = Depends(lambda: 1),
        ) -> AsyncIterator[NumberSchema]:
            yield NumberSchema(value=value)

        @staticmethod
        @rest.query
        async def second(
            value: int = Depends(lambda: 2),
        ) -> AsyncIterator[NumberSchema]:
            yield NumberSchema(value=value)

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
        first = await client.get("/api/public/v0/catalog/first")
        second = await client.get("/api/public/v0/catalog/second")

    assert first.content == b'{"value":1}\n'
    assert second.content == b'{"value":2}\n'
    assert [item.value async for item in CatalogService.first()] == [1]
    assert [item.value async for item in CatalogService.second()] == [2]


@pytest.mark.asyncio
async def test_facade_static_async_generator_uses_settings_and_lifecycle() -> (
    None
):
    class Settings(BaseSettings):
        value: int

    @rest
    class StreamsService:
        @rest.query
        @staticmethod
        async def values(
            settings: Settings = Depends(),
        ) -> AsyncIterator[NumberSchema]:
            yield NumberSchema(value=settings.value)

        @staticmethod
        @rest.query
        async def more(
            settings: Settings = Depends(),
        ) -> AsyncIterator[NumberSchema]:
            yield NumberSchema(value=settings.value + 1)

    class Public(Facade):
        streams: StreamsService

    module = Module(Public, Settings(value=5))
    async with module as facade:
        stream = facade.streams.values()
        assert (await anext(stream)).value == 5
        assert [item.value async for item in facade.streams.more()] == [6]

    with pytest.raises(FastSproutError, match="closed"):
        await anext(stream)

    api = Rest()
    api.include(module)
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        values = await client.get("/api/public/v0/streams/values")
        more = await client.get("/api/public/v0/streams/more")

    assert values.content == b'{"value":5}\n'
    assert more.content == b'{"value":6}\n'


@pytest.mark.asyncio
async def test_static_async_generator_cannot_be_reexported() -> None:
    @rest
    class StreamsService:
        @staticmethod
        @rest.query
        async def values() -> AsyncIterator[NumberSchema]:
            yield NumberSchema(value=1)

    class Source(Facade):
        streams: StreamsService

    async with Module(Source) as source:

        class Consumer(Facade):
            values: Callable[[], AsyncIterator[NumberSchema]]

            def __init__(self) -> None:
                self.values = source.streams.values

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Consumer):
                pass


@pytest.mark.asyncio
async def test_static_async_generator_closes_its_dependency_on_shutdown() -> (
    None
):
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        try:
            yield 1
        finally:
            events.append("dependency closed")

    @rest
    class StreamsService:
        @staticmethod
        @rest.query
        async def values(
            value: int = Depends(resource),
        ) -> AsyncIterator[NumberSchema]:
            try:
                yield NumberSchema(value=value)
            finally:
                events.append("generator closed")

    class Public(Facade):
        streams: StreamsService

    async with Module(Public) as facade:
        stream = facade.streams.values()
        assert (await anext(stream)).value == 1

    assert events == ["generator closed", "dependency closed"]


@pytest.mark.asyncio
async def test_inherited_static_async_generator_does_not_change_parent() -> (
    None
):
    class BaseCatalog:
        @staticmethod
        async def values() -> AsyncIterator[NumberSchema]:
            yield NumberSchema(value=1)

    original = vars(BaseCatalog)["values"]

    @rest
    class CatalogService(BaseCatalog):
        pass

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
        response = await client.post("/api/public/v0/catalog")

    assert response.content == b'{"value":1}\n'
    assert vars(BaseCatalog)["values"] is original


@pytest.mark.asyncio
async def test_static_sync_generators_work_in_both_decorator_orders() -> None:
    @rest
    class CatalogService:
        @rest.query
        @staticmethod
        def first(value: int = Depends(lambda: 1)) -> Iterator[NumberSchema]:
            yield NumberSchema(value=value)

        @staticmethod
        @rest.query
        def second(value: int = Depends(lambda: 2)) -> Iterator[NumberSchema]:
            yield NumberSchema(value=value)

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
        first = await client.get("/api/public/v0/catalog/first")
        second = await client.get("/api/public/v0/catalog/second")

    assert first.content == b'{"value":1}\n'
    assert second.content == b'{"value":2}\n'
    assert [item.value for item in CatalogService.first()] == [1]
    assert [item.value for item in CatalogService.second()] == [2]


@pytest.mark.asyncio
async def test_static_sync_generator_respects_module_lifetime() -> None:
    closed: list[bool] = []

    @rest
    class CatalogService:
        @staticmethod
        def values() -> Generator[NumberSchema, int, None]:
            try:
                received = yield NumberSchema(value=1)
                yield NumberSchema(value=received)
            finally:
                closed.append(True)

    class Public(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    async with Module(Public) as facade:
        stream = facade.catalog.values()
        assert next(stream).value == 1
        assert stream.send(2).value == 2

    assert closed == [True]
    with pytest.raises(FastSproutError, match="closed"):
        next(stream)


@pytest.mark.asyncio
async def test_facade_static_generators_use_module_settings() -> None:
    class Settings(BaseSettings):
        value: int

    @rest
    class StreamsService:
        @rest.query
        @staticmethod
        def first(settings: Settings = Depends()) -> Iterator[NumberSchema]:
            yield NumberSchema(value=settings.value)

        @staticmethod
        @rest.query
        def second(settings: Settings = Depends()) -> Iterator[NumberSchema]:
            yield NumberSchema(value=settings.value + 1)

    class Public(Facade):
        streams: StreamsService

    api = Rest()
    api.include(Module(Public, Settings(value=5)))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        first = await client.get("/api/public/v0/streams/first")
        second = await client.get("/api/public/v0/streams/second")

    assert first.content == b'{"value":5}\n'
    assert second.content == b'{"value":6}\n'
