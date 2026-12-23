"""Inject the result of a function into a REST service action."""

import asyncio

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class PriceRequestSchema(BaseSchema):
    quantity: int


class PriceSchema(BaseSchema):
    amount: int


def current_rate() -> int:
    return 12


@rest
class PricesService:
    @action
    async def calculate(
        self, request: PriceRequestSchema, rate: int = Depends(current_rate)
    ) -> PriceSchema:
        return PriceSchema(amount=request.quantity * rate)


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/03-service-dependency/v0/prices", json={"quantity": 2}
        )
        response.raise_for_status()
        assert response.json() == {"amount": 24}
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
