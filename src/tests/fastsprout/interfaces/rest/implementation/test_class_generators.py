from collections.abc import AsyncIterator, Callable, Generator, Iterator

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic_settings import BaseSettings

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class NameSchema(BaseSchema):
    value: str


class NumberSchema(BaseSchema):
    value: int


def test_generator_class_method_keeps_ordinary_binding() -> None:
    @rest
    class CatalogService:
        # Exercise generator methods exposed by the class declaration.
        @classmethod
        # pylint: disable=missing-action-decorator
        def names(cls) -> Iterator[NameSchema]:
            yield NameSchema(value=cls.__name__)

    assert [item.value for item in CatalogService.names()] == ["CatalogService"]


@pytest.mark.asyncio
async def test_sync_class_generators_use_module_and_subclass() -> None:
    class Settings(BaseSettings):
        value: int

    @rest
    class ParentService:
        @rest.query
        @classmethod
        def first(cls, settings: Settings = Depends()) -> Iterator[NameSchema]:
            yield NameSchema(value=f"{cls.__name__}:{settings.value}")

        @classmethod
        @rest.query
        def second(cls, settings: Settings = Depends()) -> Iterator[NameSchema]:
            yield NameSchema(value=f"{cls.__name__}:{settings.value + 1}")

    class PublicService(ParentService):
        pass

    class Namespace(Facade):
        actions: PublicService

    module = Module(Namespace, Settings(value=7))
    async with module as public:
        stream = public.actions.first()
        assert next(stream).value == "PublicService:7"
        assert [item.value for item in public.actions.second()] == [
            "PublicService:8"
        ]
    with pytest.raises(FastSproutError, match="closed"):
        next(stream)

    api = Rest()
    api.include(module)
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        first = await client.get("/api/namespace/v0/public/first")
        second = await client.get("/api/namespace/v0/public/second")

    assert first.content == b'{"value":"PublicService:7"}\n'
    assert second.content == b'{"value":"PublicService:8"}\n'


@pytest.mark.asyncio
async def test_sync_service_class_generator_cleanup_and_ownership() -> None:
    events: list[str] = []

    @rest
    class CatalogService:
        @classmethod
        @rest.query
        def values(cls) -> Generator[NumberSchema, int, None]:
            try:
                received = yield NumberSchema(value=1)
                yield NumberSchema(value=received)
            finally:
                events.append("generator closed")

    class Public(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    async with Module(Public) as public:
        stream = public.catalog.values()
        assert next(stream).value == 1
        assert stream.send(2).value == 2

        class Orders(Facade):
            values: Callable[[], Iterator[NumberSchema]]

            def __init__(self) -> None:
                self.values = public.catalog.values

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Orders):
                pytest.fail("A foreign action was re-exported")

    assert events == ["generator closed"]


@pytest.mark.asyncio
async def test_sync_class_generator_http_closes_async_dependency() -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        try:
            yield 3
        finally:
            events.append("dependency closed")

    @rest
    class ValuesService:
        @classmethod
        @rest.query
        def values(
            cls, value: int = Depends(resource)
        ) -> Iterator[NumberSchema]:
            try:
                yield NumberSchema(value=value)
            finally:
                events.append("generator closed")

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

    assert response.content == b'{"value":3}\n'
    assert events == ["generator closed", "dependency closed"]


@pytest.mark.asyncio
async def test_async_class_generators_use_module_and_subclass() -> None:
    class Settings(BaseSettings):
        value: int

    @rest
    class ParentService:
        @rest.query
        @classmethod
        async def first(
            cls, settings: Settings = Depends()
        ) -> AsyncIterator[NameSchema]:
            yield NameSchema(value=f"{cls.__name__}:{settings.value}")

        @classmethod
        @rest.query
        async def second(
            cls, settings: Settings = Depends()
        ) -> AsyncIterator[NameSchema]:
            yield NameSchema(value=f"{cls.__name__}:{settings.value + 1}")

    class PublicService(ParentService):
        pass

    class Namespace(Facade):
        actions: PublicService

    module = Module(Namespace, Settings(value=7))
    async with module as public:
        stream = public.actions.first()
        assert (await anext(stream)).value == "PublicService:7"
        assert [item.value async for item in public.actions.second()] == [
            "PublicService:8"
        ]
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
        first = await client.get("/api/namespace/v0/public/first")
        second = await client.get("/api/namespace/v0/public/second")

    assert first.content == b'{"value":"PublicService:7"}\n'
    assert second.content == b'{"value":"PublicService:8"}\n'


@pytest.mark.asyncio
async def test_service_class_generator_cleanup_and_ownership() -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        try:
            yield 1
        finally:
            events.append("dependency closed")

    @rest
    class CatalogService:
        @classmethod
        @rest.query
        async def values(
            cls, value: int = Depends(resource)
        ) -> AsyncIterator[NumberSchema]:
            try:
                yield NumberSchema(value=value)
            finally:
                events.append("generator closed")

    class Public(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    module = Module(Public)
    async with module as public:
        stream = public.catalog.values()
        assert (await anext(stream)).value == 1

        class Orders(Facade):
            values: Callable[[], AsyncIterator[NumberSchema]]

            def __init__(self) -> None:
                self.values = public.catalog.values

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Orders):
                pytest.fail("A foreign action was re-exported")

    assert events == ["generator closed", "dependency closed"]

    api = Rest()
    api.include(module)
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/catalog")

    assert response.content == b'{"value":1}\n'
    assert events == ["generator closed", "dependency closed"] * 2
