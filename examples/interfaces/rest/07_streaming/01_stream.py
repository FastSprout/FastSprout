"""Stream typed results as JSON Lines with FastAPI."""

import asyncio
from typing import AsyncIterator

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestREST


class PriceSchema(BaseSchema):
    amount: int


@rest.query
async def prices() -> AsyncIterator[PriceSchema]:
    for amount in (12, 24):
        yield PriceSchema(amount=amount)


async def main() -> None:
    api = REST()
    api.include(Module.from_namespace(__name__))
    app = api.asgi(Boot(api))
    async with (
        TestREST(app) as client,
        client.stream("GET", "/api/01-stream/v0/prices") as response,
    ):
        response.raise_for_status()
        async for line in response.aiter_lines():
            print(line)


if __name__ == "__main__":
    asyncio.run(main())
