"""Clean up nested service dependencies when an action fails."""

import asyncio
from collections.abc import AsyncIterator, Callable

import pytest

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


def make_audit(
    name: str, events: list[str]
) -> Callable[[], AsyncIterator[None]]:
    async def dependency() -> AsyncIterator[None]:
        events.append(f"open:{name}")
        try:
            yield
        except FastSproutError:
            events.append(f"error:{name}")
            raise
        finally:
            events.append(f"close:{name}")

    return dependency


async def test_error_unwinds_dependencies_across_modules() -> None:
    events: list[str] = []

    class PriceSchema(BaseSchema):
        price: int

    @rest
    class PricesService:
        audit = Depends(make_audit("prices", events))

        @rest.query
        async def get_price(self) -> PriceSchema:
            raise FastSproutError("failed")

    class Catalog(Facade):
        prices: PricesService

    expected = [
        "open:orders",
        "open:prices",
        "error:prices",
        "close:prices",
        "error:orders",
        "close:orders",
    ]

    async with Module(Catalog) as catalog:

        @rest
        class OrdersService:
            audit = Depends(make_audit("orders", events))

            @rest.query
            async def quote(self) -> PriceSchema:
                return await catalog.prices.get_price()

        class Orders(Facade):
            orders: OrdersService

        module = Module(Orders)
        api = Rest()
        api.include(module)
        async with module as orders:
            with pytest.raises(FastSproutError, match="failed"):
                await orders.orders.quote()
        assert events == expected

        events.clear()
        async with TestRest(api.asgi(Boot(api))) as client:
            with pytest.raises(FastSproutError, match="failed"):
                await client.get("/api/orders/v0/orders")
        assert events == expected


@pytest.mark.parametrize("via_rest", [False, True])
async def test_cancellation_closes_nested_dependencies(via_rest: bool) -> None:
    events: list[str] = []
    started = asyncio.Event()
    pending = asyncio.Event()

    async def audit_dependency() -> AsyncIterator[None]:
        value = len(events)
        events.append(f"open:{value}")
        try:
            yield
        finally:
            events.append(f"close:{value}")

    class PriceSchema(BaseSchema):
        price: int

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def inner(self) -> PriceSchema:
            started.set()
            await pending.wait()
            return PriceSchema(price=1)

        @rest.query
        async def outer(self) -> PriceSchema:
            return await self.inner()

    class Catalog(Facade):
        prices: PricesService

    module = Module(Catalog)
    api = Rest()
    api.include(module)
    if via_rest:
        async with TestRest(api.asgi(Boot(api))) as client:
            task = asyncio.create_task(
                client.get("/api/catalog/v0/prices/outer")
            )
            await started.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
    else:
        async with module as catalog:
            task = asyncio.create_task(catalog.prices.outer())
            await started.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    assert events == ["open:0", "open:1", "close:1", "close:0"]
