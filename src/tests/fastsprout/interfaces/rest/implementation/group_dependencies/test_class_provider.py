"""Discover nested groups without eagerly creating class dependencies."""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, DependencyInjector, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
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
