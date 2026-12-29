"""Generate a typed client for a quote and a stream of volume prices."""

import asyncio
from typing import AsyncIterator

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, PositiveInt
from fastsprout.interfaces.common import Network
from fastsprout.interfaces.grpc import GRPC, grpc
from fastsprout.modular import Module


class OrderSchema(BaseSchema):
    quantity: PositiveInt


class PriceSchema(BaseSchema):
    total: int


@grpc
class PricesService:
    @action
    async def quote(self, request: OrderSchema) -> PriceSchema:
        return PriceSchema(total=12 * request.quantity)

    @grpc
    async def volumes(self, request: OrderSchema) -> AsyncIterator[PriceSchema]:
        for quantity in range(1, request.quantity + 1):
            yield await self.quote(OrderSchema(quantity=quantity))


boot = Boot(Network(GRPC()), modules=(Module.from_namespace(__name__),))


async def main() -> None:
    service = PricesService()
    async for price in service.volumes(OrderSchema(quantity=3)):
        print(price.total)


if __name__ == "__main__":
    asyncio.run(main())
