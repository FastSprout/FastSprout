"""Send typed events over a server-sent event stream."""

import asyncio
from typing import AsyncIterator

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import (
    EventSourceResponse,
    Rest,
    ServerSentEventSchema,
    rest,
)
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class PriceSchema(BaseSchema):
    amount: int


@rest.get(response_class=EventSourceResponse)
async def prices() -> AsyncIterator[ServerSentEventSchema]:
    for amount in (12, 24):
        yield ServerSentEventSchema(
            data=PriceSchema(amount=amount), event="price", id=str(amount)
        )


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        async with client.stream(
            "GET", "/api/02-server-sent-events/v0/prices"
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line:
                    print(line)


if __name__ == "__main__":
    asyncio.run(main())
