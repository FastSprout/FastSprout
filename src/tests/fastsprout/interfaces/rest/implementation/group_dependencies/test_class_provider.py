"""Discover nested groups without eagerly creating class dependencies."""

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, DependencyInjector, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


async def test_class_provider_override_can_expose_nested_routes() -> None:
    class ItemsBase:
        pass

    class ItemsSchema(BaseSchema):
        count: int

    @rest
    class ItemsService(ItemsBase):
        @rest.query
        async def count(self) -> ItemsSchema:
            return ItemsSchema(count=2)

    @rest
    class OrdersService:
        items: ItemsBase = Depends(ItemsBase)

    class Catalog(Facade):
        orders: OrdersService

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_overrides[ItemsBase] = ItemsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/orders/items/count")

    assert response.status_code == 200
    assert response.json() == {"count": 2}


async def test_annotated_request_provider_runs_only_during_requests() -> None:
    calls: list[int] = []

    async def lookup() -> int:
        calls.append(1)
        return len(calls)

    class CountSchema(BaseSchema):
        value: int

    @rest
    class PricesService:
        count: int = Depends(lookup)

        @rest.query
        async def current(self) -> CountSchema:
            return CountSchema(value=self.count)

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        assert calls == []
        for expected in (1, 2):
            response = await client.get("/api/catalog/v0/prices")
            assert response.json() == {"value": expected}


class ServiceSettings(BaseSettings):
    label: str


class ValueSchema(BaseSchema):
    value: str


async def test_method_dependency_honors_native_and_core_overrides() -> None:
    # given
    calls: list[str] = []
    injectors: list[DependencyInjector] = []

    @rest
    class PricesService:
        @action
        async def authorize(
            self, settings: ServiceSettings = Depends()
        ) -> None:
            calls.append(f"original:{settings.label}")

        @rest.get("/price", dependencies=[Depends(authorize)])
        async def price(self) -> ValueSchema:
            return ValueSchema(value="ok")

    async def native_override(settings: ServiceSettings = Depends()) -> None:
        calls.append(f"native:{settings.label}")

    async def core_override(settings: ServiceSettings = Depends()) -> None:
        calls.append(f"core:{settings.label}")

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(
        Module(
            Catalog, ServiceSettings(label="module"), configure=injectors.append
        )
    )
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        statuses = [(await client.get("/api/catalog/v0/price")).status_code]
        app.dependency_overrides[PricesService.authorize] = native_override
        statuses.append((await client.get("/api/catalog/v0/price")).status_code)
        injectors[0].dependency_overrides[PricesService.authorize] = (
            core_override
        )
        statuses.append((await client.get("/api/catalog/v0/price")).status_code)
        del app.dependency_overrides[PricesService.authorize]
        statuses.append((await client.get("/api/catalog/v0/price")).status_code)

    # then
    assert statuses == [200] * 4
    assert calls == [
        "original:module",
        "native:module",
        "native:module",
        "core:module",
    ]


async def test_static_method_dependency_honors_class_overrides() -> None:
    # given
    calls: list[str] = []
    injectors: list[DependencyInjector] = []

    @rest
    class PricesService:
        @staticmethod
        @action
        async def authorize(settings: ServiceSettings = Depends()) -> None:
            calls.append(f"original:{settings.label}")

        @rest.get("/price", dependencies=[Depends(authorize)])
        async def price(self) -> ValueSchema:
            return ValueSchema(value="ok")

    async def override(settings: ServiceSettings = Depends()) -> None:
        calls.append(f"override:{settings.label}")

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(
        Module(
            Catalog, ServiceSettings(label="module"), configure=injectors.append
        )
    )
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        responses = [(await client.get("/api/catalog/v0/price")).status_code]
        app.dependency_overrides[PricesService.authorize] = override
        responses.append(
            (await client.get("/api/catalog/v0/price")).status_code
        )
        del app.dependency_overrides[PricesService.authorize]
        injectors[0].dependency_overrides[PricesService.authorize] = override
        responses.append(
            (await client.get("/api/catalog/v0/price")).status_code
        )

    # then
    assert responses == [200, 200, 200]
    assert calls == ["original:module", "override:module", "override:module"]
