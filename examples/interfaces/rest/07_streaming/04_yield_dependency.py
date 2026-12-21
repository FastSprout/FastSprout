"""Keep a yield dependency open while streaming prices."""

import asyncio
from typing import AsyncIterator

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class PriceSchema(BaseSchema):
    amount: int


async def rate() -> AsyncIterator[int]:
    yield 12


@rest.query
async def prices(value: int = Depends(rate)) -> AsyncIterator[PriceSchema]:
    for quantity in (1, 2):
        yield PriceSchema(amount=value * quantity)


async def main() -> None:
    direct = [price.amount async for price in prices()]
    assert direct == [12, 24]
    print(direct)

    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        async with client.stream(
            "GET", "/api/04-yield-dependency/v0/prices"
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                print(line)


if __name__ == "__main__":
    asyncio.run(main())
