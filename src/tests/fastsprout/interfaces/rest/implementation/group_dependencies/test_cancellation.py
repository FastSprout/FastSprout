"""Clean up nested request dependencies on failure and cancellation."""

import asyncio
from collections.abc import AsyncIterator

import pytest

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.core.exceptions import FastSproutError
from fastsprout.interfaces.rest import Request, Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.parametrize(
    "error", [asyncio.CancelledError(), FastSproutError("failed")]
)
async def test_nested_request_field_closes_before_outer_recovers(
    error: asyncio.CancelledError | FastSproutError,
) -> None:
    # given
    events: list[str] = []

    async def audit(request: Request) -> AsyncIterator[str]:
        value = f"{request.headers['x-token']}-{len(events)}"
        events.append(f"open:{value}")
        try:
            yield value
        finally:
            events.append(f"close:{value}")

    class ValueSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        field = Depends(audit)

        @rest.query
        async def inner(self) -> ValueSchema:
            raise error

        @rest.query
        async def outer(self) -> ValueSchema:
            try:
                await self.inner()
            except (asyncio.CancelledError, FastSproutError):
                events.append("outer-recovered")
            return ValueSchema(value=self.field)

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/prices/outer", headers={"x-token": "a"}
        )

    # then
    assert response.json() == {"value": "a-0"}
    assert events == [
        "open:a-0",
        "open:a-1",
        "close:a-1",
        "outer-recovered",
        "close:a-0",
    ]
