"""Validate query parameters on a REST action."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Field
from fastsprout.interfaces.rest import Query, Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class PriceQuerySchema(BaseSchema):
    price_limit: Field[int] = Field(ge=1, le=3, alias="price-limit")


class PricesSchema(BaseSchema):
    values: list[int]


@rest.query
async def prices(query: Annotated[PriceQuerySchema, Query()]) -> PricesSchema:
    return PricesSchema(values=[12, 24, 36][: query.price_limit])


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/02-query/v0/prices?price-limit=1")
        response.raise_for_status()
        print(response.json())
        response = await client.get("/api/02-query/v0/prices?price-limit=0")
        assert response.status_code == 422
        print(response.status_code)


if __name__ == "__main__":
    asyncio.run(main())
