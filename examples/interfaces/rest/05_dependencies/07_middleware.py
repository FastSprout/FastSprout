"""Observe an action result before its dependency closes."""

import asyncio
from typing import AsyncIterator

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Middleware
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class PriceSchema(BaseSchema):
    amount: int


async def audit() -> AsyncIterator[None]:
    print("Audit started")
    try:
        yield
    finally:
        print("Audit closed")


def record(result: object) -> None:
    print(f"Result: {result}")


@rest
class PricesService:
    audit = Middleware(audit, on_result=record)

    @rest.query
    async def current(self) -> PriceSchema:
        return PriceSchema(amount=12)


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/07-middleware/v0/prices")
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
