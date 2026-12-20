"""Observe native results before dependency cleanup."""

import asyncio
from collections.abc import AsyncIterator, Iterator
from functools import partial

import pytest

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError, Middleware
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class PriceSchema(BaseSchema):
    amount: int


class CountSchema(BaseSchema):
    count: int


async def record(events: list[object]) -> AsyncIterator[None]:
    events.append("enter")
    try:
        yield
    except (FastSproutError, asyncio.CancelledError):
        events.append("error")
        raise
    finally:
        events.append("close")


@pytest.mark.parametrize(
    "error", [FastSproutError("failed"), asyncio.CancelledError()]
)
async def test_nested_middleware_receives_native_results_and_errors(
    error: FastSproutError | asyncio.CancelledError,
) -> None:
    events: list[object] = []
    audit = partial(record, events)

    @action(dependencies=[Middleware(audit, on_result=events.append)])
    async def read() -> CountSchema:
        return CountSchema(count=12)

    @rest
    class PricesService:
        audit_field = Middleware(
            audit, on_result=events.append, use_cache=False
        )

        @rest.get("/prices")
        async def price(self) -> PriceSchema:
            return PriceSchema(amount=(await read()).count)

        @action
        async def fail(self) -> None:
            raise error

    class Catalog(Facade):
        prices: PricesService

    module = Module(Catalog)
    expected = [
        "enter",
        "enter",
        CountSchema(count=12),
        PriceSchema(amount=12),
        "close",
        "close",
    ]
    async with module as catalog:
        await catalog.prices.price()
        assert events == expected
        events.clear()
        with pytest.raises(type(error)):
            await catalog.prices.fail()
        assert events == ["enter", "error", "close"]
    events.clear()
    api = Rest()
    api.include(module)
    async with TestRest(api.asgi(Boot(api))) as client:
        assert (await client.get("/api/catalog/v0/prices")).json() == {
            "amount": 12
        }
    assert events == expected


async def test_sync_and_stream_middleware_observe_completion_once() -> None:
    results: list[object] = []

    @rest
    class CountsService:
        audit = Middleware(lambda: None, on_result=results.append)

        @rest.get("/total")
        def total(self) -> CountSchema:
            return CountSchema(count=1)

        @rest.get("/values")
        def values(self) -> Iterator[CountSchema]:
            yield CountSchema(count=2)

        @rest.get("/rows")
        async def rows(self) -> AsyncIterator[CountSchema]:
            yield CountSchema(count=3)

    class Catalog(Facade):
        counts: CountsService

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        for path in ("total", "values", "rows"):
            response = await client.get(f"/api/catalog/v0/{path}")
            assert response.status_code == 200
    assert results == [CountSchema(count=1), None, None]
