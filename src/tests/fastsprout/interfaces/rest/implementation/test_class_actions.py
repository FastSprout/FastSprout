from collections.abc import Awaitable, Callable

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class NameSchema(BaseSchema):
    value: str


class NumberSchema(BaseSchema):
    value: int


async def test_callable_facade_field_preserves_its_rest_declaration() -> None:
    # given
    class GetItem:
        @rest.query
        async def __call__(self, item_id: int) -> str:
            return f"Item {item_id}"

    class Catalog(Facade):
        items: GetItem

    module = Module(Catalog)
    api = Rest()
    api.include(module)

    # when
    async with module as catalog:
        direct = await catalog.items(item_id=5)
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/items/5")

    # then
    assert response.status_code == 200
    assert response.json() == direct == "Item 5"


@pytest.mark.asyncio
async def test_class_methods_preserve_class_binding_and_module_lifecycle() -> (
    None
):
    @rest
    class ParentService:
        @rest.query
        @classmethod
        async def first(cls) -> NameSchema:
            return NameSchema(value=cls.__name__)

        @classmethod
        @rest.query
        async def second(cls) -> NameSchema:
            return NameSchema(value=cls.__name__)

    class PublicService(ParentService):
        pass

    class Namespace(Facade):
        actions: PublicService

    module = Module(Namespace)
    async with module as public:
        saved = public.actions.first
        assert (await saved()).value == "PublicService"
        assert (await public.actions.second()).value == "PublicService"
    with pytest.raises(FastSproutError):
        await saved()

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

    assert first.json() == second.json() == {"value": "PublicService"}


@pytest.mark.asyncio
async def test_service_class_method_is_exposed() -> None:
    @rest
    class CatalogService:
        @rest.query
        @classmethod
        async def values(cls) -> NameSchema:
            return NameSchema(value=cls.__name__)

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

    assert response.json() == {"value": "CatalogService"}


@pytest.mark.asyncio
async def test_class_method_uses_module_settings_and_action_dependencies() -> (
    None
):
    calls: list[str] = []

    class Settings(BaseSettings):
        value: int

    def check() -> None:
        calls.append("check")

    @rest
    class CatalogService:
        @classmethod
        @rest.query
        @action(dependencies=[Depends(check)])
        async def value(cls, settings: Settings = Depends()) -> NumberSchema:
            return NumberSchema(value=settings.value)

    class Public(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    module = Module(Public, Settings(value=7))
    async with module as public:
        assert (await public.catalog.value()).value == 7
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

    assert response.json() == {"value": 7}
    assert calls == ["check", "check"]


def test_synchronous_class_method_keeps_ordinary_binding() -> None:
    @rest
    class CatalogService:
        # Exercise the ordinary classmethod descriptor without an action wrapper.
        @classmethod
        # pylint: disable=missing-action-decorator
        def name(cls) -> NameSchema:
            return NameSchema(value=cls.__name__)

    assert CatalogService.name().value == "CatalogService"


@pytest.mark.asyncio
async def test_synchronous_class_methods_use_subclass_and_module_settings() -> (
    None
):
    class Settings(BaseSettings):
        value: int

    @rest
    class ParentService:
        @rest.query
        @classmethod
        def first(cls, settings: Settings = Depends()) -> NameSchema:
            return NameSchema(value=f"{cls.__name__}:{settings.value}")

        @classmethod
        @rest.query
        def second(cls, settings: Settings = Depends()) -> NameSchema:
            return NameSchema(value=f"{cls.__name__}:{settings.value}")

    class PublicService(ParentService):
        pass

    class Namespace(Facade):
        actions: PublicService

    module = Module(Namespace, Settings(value=7))
    async with module as public:
        saved = public.actions.first
        assert saved().value == "PublicService:7"
        assert public.actions.second().value == "PublicService:7"
    with pytest.raises(FastSproutError):
        saved()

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

    assert first.json() == second.json() == {"value": "PublicService:7"}


@pytest.mark.asyncio
async def test_class_method_cannot_be_reexported_by_another_module() -> None:
    @rest
    class CatalogService:
        @rest.query
        @classmethod
        async def name(cls) -> NameSchema:
            return NameSchema(value=cls.__name__)

    class Public(Facade):
        catalog: CatalogService

    async with Module(Public) as public:

        class Orders(Facade):
            name: Callable[[], Awaitable[NameSchema]]

            def __init__(self) -> None:
                self.name = public.catalog.name

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Orders):
                pytest.fail("A foreign action was re-exported")


@pytest.mark.asyncio
async def test_synchronous_service_class_method_and_ownership() -> None:
    @rest
    class CatalogService:
        @classmethod
        @rest.query
        def name(cls) -> NameSchema:
            return NameSchema(value=cls.__name__)

    class Public(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    module = Module(Public)
    async with module as public:

        class Orders(Facade):
            name: Callable[[], NameSchema]

            def __init__(self) -> None:
                self.name = public.catalog.name

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Orders):
                pytest.fail("A foreign action was re-exported")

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

    assert response.json() == {"value": "CatalogService"}
