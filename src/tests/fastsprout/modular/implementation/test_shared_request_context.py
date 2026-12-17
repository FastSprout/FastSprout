"""Module-owned dependencies do not partition the caller's request context."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import cast

import pytest

from fastsprout.actions import action
from fastsprout.core import Context, Schema, dataclass
from fastsprout.core.context import current_context
from fastsprout.modular import Facade, Module


@dataclass
class Request(Schema):
    label: str


@pytest.mark.parametrize("child_task", [False, True])
async def test_context_flows_across_module_owners(child_task: bool) -> None:
    closed: list[Request] = []

    async def open_request(label: str) -> AsyncIterator[Request]:
        request = Request(label=label)
        try:
            yield request
        finally:
            closed.append(request)

    current: Request = Context()
    supplied: Request = Context(open_request)

    @action
    async def read_price(request: Request = current) -> Request:
        await asyncio.sleep(0)
        assert current_context() == {Request: request}
        return request

    class Catalog(Facade):
        price: Callable[[], Awaitable[Request]] = read_price

    @action
    async def prepare_quote(
        catalog: Catalog, request: Request = current
    ) -> Request:
        price = catalog.price()
        assert (
            await (asyncio.create_task(price) if child_task else price)
            is request
        )
        assert not any(value is request for value in closed)
        return request

    class Orders(Facade):
        quote = cast(Callable[[Catalog], Awaitable[Request]], prepare_quote)

    @action
    async def run(
        catalog: Catalog,
        orders: Orders,
        label: str,
        request: Request = supplied,
    ) -> Request:
        assert await orders.quote(catalog) is request
        return request

    async with Module(Catalog) as catalog, Module(Orders) as orders:
        results = await asyncio.gather(
            run(catalog, orders, "a"), run(catalog, orders, "b")
        )
        assert [request.label for request in results] == ["a", "b"]
        assert {id(request) for request in closed} == {
            id(request) for request in results
        }
        assert len(closed) == 2
