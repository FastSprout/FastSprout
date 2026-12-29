"""Calculate a price in a unary gRPC method."""

import asyncio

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
async def quote(request: OrderSchema) -> PriceSchema:
    """Enter the number of items to calculate the total in EUR."""
    return PriceSchema(total=12 * request.quantity)


boot = Boot(Network(GRPC()), modules=(Module.from_namespace(__name__),))


if __name__ == "__main__":
    print(asyncio.run(quote(OrderSchema(quantity=3))))
