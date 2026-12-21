"""Preserve dependency caching within nested REST service actions."""

from collections.abc import AsyncIterator

import pytest

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Request, Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.parametrize("field_cached", [True, False])
async def test_uncached_action_parameters_and_service_field(
    field_cached: bool,
) -> None:
    # given
    events: list[str] = []

    async def audit(request: Request) -> AsyncIterator[str]:
        value = f"{request.headers['x-request-id']}-{len(events)}"
        events.append(f"open:{value}")
        try:
            yield value
        finally:
            events.append(f"close:{value}")

    class ValuesSchema(BaseSchema):
        values: list[str]

    @rest
    class PricesService:
        field = Depends(audit, use_cache=field_cached)

        @rest.query
        async def inner(
            self,
            first: str = Depends(audit, use_cache=False),
            second: str = Depends(audit, use_cache=False),
        ) -> ValuesSchema:
            return ValuesSchema(values=[first, second, self.field])

        @rest.query
        async def outer(self) -> ValuesSchema:
            result = await self.inner()
            return ValuesSchema(values=[*result.values, self.field])

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/prices/outer", headers={"x-request-id": "a"}
        )

    # then
    if field_cached:
        assert response.json() == {"values": ["a-1", "a-2", "a-1", "a-0"]}
        assert events == [
            "open:a-0",
            "open:a-1",
            "open:a-2",
            "close:a-2",
            "close:a-1",
            "close:a-0",
        ]
    else:
        assert response.json() == {"values": ["a-1", "a-2", "a-3", "a-0"]}
        assert events == [
            "open:a-0",
            "open:a-1",
            "open:a-2",
            "open:a-3",
            "close:a-3",
            "close:a-2",
            "close:a-1",
            "close:a-0",
        ]
