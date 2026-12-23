from collections.abc import AsyncIterator, Awaitable, Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class ValueSchema(BaseSchema):
    value: int


def test_static_facade_field_exposes_existing_action() -> None:
    @action
    async def get_total() -> int:
        return 17

    class FacadeWithAction(Facade):
        total: Callable[[], Awaitable[int]] = staticmethod(
            rest.query(get_total)
        )

    api = Rest()
    api.include(Module(FacadeWithAction))
    with TestClient(api.asgi(Boot(api))) as client:
        assert client.get("/api/facade-with-action/v0/total").json() == 17


@pytest.mark.asyncio
async def test_service_exposes_static_methods() -> None:
    # given
    class BaseCatalog:
        @staticmethod
        def inherited() -> ValueSchema:
            return ValueSchema(value=2)

    @rest
    # pylint: disable-next=missing-action-decorator
    class LocalCatalogService(BaseCatalog):
        # Exercise REST discovery through the class decorator.
        @staticmethod
        # pylint: disable=missing-action-decorator
        def count() -> ValueSchema:
            return ValueSchema(value=3)

        @staticmethod
        # pylint: disable=missing-action-decorator
        async def total() -> ValueSchema:
            return ValueSchema(value=4)

    class Public(Facade):
        catalog: LocalCatalogService

        def __init__(self) -> None:
            self.catalog = LocalCatalogService()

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
        inherited = await client.post("/api/public/v0/local-catalog/inherited")
        count = await client.post("/api/public/v0/local-catalog/count")
        total = await client.post("/api/public/v0/local-catalog/total")

    # then
    assert [inherited.status_code, count.status_code, total.status_code] == [
        200,
        200,
        200,
    ]
    assert [inherited.json(), count.json(), total.json()] == [
        {"value": 2},
        {"value": 3},
        {"value": 4},
    ]
    assert LocalCatalogService.count().value == 3
    assert (await LocalCatalogService.total()).value == 4


@rest
class CatalogService:
    @rest.query
    @staticmethod
    def first() -> ValueSchema:
        return ValueSchema(value=1)

    @staticmethod
    @rest.query
    def second() -> ValueSchema:
        return ValueSchema(value=2)

    @rest.query
    @staticmethod
    async def third() -> ValueSchema:
        return ValueSchema(value=3)

    @staticmethod
    @rest.query
    async def fourth() -> ValueSchema:
        return ValueSchema(value=4)


class Public(Facade):
    catalog: CatalogService

    def __init__(self) -> None:
        self.catalog = CatalogService()


@pytest.mark.asyncio
async def test_static_action_allows_either_decorator_order() -> None:
    # given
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
        first = await client.get("/api/public/v0/catalog/first")
        second = await client.get("/api/public/v0/catalog/second")
        third = await client.get("/api/public/v0/catalog/third")
        fourth = await client.get("/api/public/v0/catalog/fourth")

    # then
    assert [first.json(), second.json(), third.json(), fourth.json()] == [
        {"value": 1},
        {"value": 2},
        {"value": 3},
        {"value": 4},
    ]


@pytest.mark.asyncio
async def test_static_action_uses_module_settings_and_checks_lifecycle() -> (
    None
):
    # given
    class Settings(BaseSettings):
        value: int

    @rest
    class LocalCatalogService:
        @staticmethod
        # pylint: disable=missing-action-decorator
        def value(settings: Settings = Depends()) -> ValueSchema:
            return ValueSchema(value=settings.value)

    class Public(Facade):
        catalog: LocalCatalogService

        def __init__(self) -> None:
            self.catalog = LocalCatalogService()

    # when
    async with Module(Public, Settings(value=7)) as facade:
        action = facade.catalog.value
        result = action()

    # then
    assert result.value == 7
    with pytest.raises(FastSproutError, match="closed"):
        action()


@pytest.mark.asyncio
async def test_facade_exposes_static_actions_in_both_orders() -> None:
    # given
    @rest
    class CatalogService:
        @rest.query
        @staticmethod
        def count() -> ValueSchema:
            return ValueSchema(value=3)

        @staticmethod
        @rest.query
        async def total() -> ValueSchema:
            return ValueSchema(value=4)

    class Public(Facade):
        catalog: CatalogService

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
        count = await client.get("/api/public/v0/catalog/count")
        total = await client.get("/api/public/v0/catalog/total")

    # then
    assert count.status_code == total.status_code == 200
    assert [count.json(), total.json()] == [{"value": 3}, {"value": 4}]


@pytest.mark.asyncio
async def test_static_generators_remain_directly_callable() -> None:
    # given
    @rest
    class CatalogService:
        @staticmethod
        # pylint: disable=missing-action-decorator
        def rows() -> Iterator[ValueSchema]:
            yield ValueSchema(value=1)

        @staticmethod
        # pylint: disable=missing-action-decorator
        async def updates() -> AsyncIterator[ValueSchema]:
            yield ValueSchema(value=2)

    # when
    rows = list(CatalogService.rows())
    updates = [item async for item in CatalogService.updates()]

    # then
    assert [row.value for row in rows] == [1]
    assert [update.value for update in updates] == [2]


async def test_static_action_is_exposed_as_a_rest_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    calls: list[str] = []

    def audit() -> None:
        calls.append("audit")

    @rest
    class PricesService:
        @rest.query
        @action(dependencies=[Depends(audit)])
        @staticmethod
        async def calculate(quantity: int) -> int:
            return quantity * 12

    class Catalog(Facade):
        prices: PricesService

    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.source_version",
        lambda facade: "1.0",
    )
    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v1/prices/3")

    # then
    assert response.status_code == 200 and response.json() == 36
    assert calls == ["audit"]
