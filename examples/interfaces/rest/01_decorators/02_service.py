"""Expose a service with the default POST method."""

import asyncio

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class PriceRequestSchema(BaseSchema):
    quantity: int


class PriceSchema(BaseSchema):
    amount: int


@rest
class PricesService:
    @action
    async def calculate(self, request: PriceRequestSchema) -> PriceSchema:
        return PriceSchema(amount=request.quantity * 12)


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/02-service/v0/prices", json={"quantity": 2}
        )
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
