from asyncio import gather
from collections.abc import AsyncGenerator, Callable, Iterator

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
async def test_static_generators_keep_settings_of_each_module() -> None:
    class Settings(BaseSettings):
        value: int

    @rest
    class CatalogService:
        @staticmethod
        @rest.query
        async def async_values(
            settings: Settings = Depends(),
        ) -> AsyncGenerator[NumberSchema, None]:
            yield NumberSchema(value=settings.value)

        @staticmethod
        @rest.query
        def sync_values(
            settings: Settings = Depends(),
        ) -> Iterator[NumberSchema]:
            yield NumberSchema(value=settings.value)

    class First(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    class Second(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    first, second = Rest(), Rest()
    first.include(Module(First, Settings(value=1)))
    second.include(Module(Second, Settings(value=2)))
    first_app = first.asgi(Boot(first))
    second_app = second.asgi(Boot(second))

    async with (
        first_app.router.lifespan_context(first_app),
        second_app.router.lifespan_context(second_app),
        AsyncClient(
            transport=ASGITransport(app=first_app), base_url="http://test"
        ) as first_client,
        AsyncClient(
            transport=ASGITransport(app=second_app), base_url="http://test"
        ) as second_client,
    ):
        responses = await gather(
            first_client.get("/api/first/v0/catalog/async-values"),
            second_client.get("/api/second/v0/catalog/async-values"),
            first_client.get("/api/first/v0/catalog/sync-values"),
            second_client.get("/api/second/v0/catalog/sync-values"),
        )

    assert [response.content for response in responses] == [
        b'{"value":1}\n',
        b'{"value":2}\n',
        b'{"value":1}\n',
        b'{"value":2}\n',
    ]

    async with (
        Module(First, Settings(value=3)) as first_facade,
        Module(Second, Settings(value=4)) as second_facade,
    ):
        first_stream = first_facade.catalog.async_values()
        second_stream = second_facade.catalog.async_values()
        items = await gather(anext(first_stream), anext(second_stream))
        assert [item.value for item in items] == [3, 4]
        await first_stream.aclose()
        await second_stream.aclose()
        assert [item.value for item in first_facade.catalog.sync_values()] == [
            3
        ]
        assert [item.value for item in second_facade.catalog.sync_values()] == [
            4
        ]


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["first", "second"])
async def test_static_sync_generator_cannot_be_reexported(name: str) -> None:
    @rest
    class StreamsService:
        @rest.query
        @staticmethod
        def first() -> Iterator[NumberSchema]:
            yield NumberSchema(value=1)

        @staticmethod
        @rest.query
        def second() -> Iterator[NumberSchema]:
            yield NumberSchema(value=2)

    class Source(Facade):
        streams: StreamsService

    async with Module(Source) as source:

        class Consumer(Facade):
            values: Callable[[], Iterator[NumberSchema]]

            def __init__(self) -> None:
                self.values = getattr(source.streams, name)

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Consumer):
                pass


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
