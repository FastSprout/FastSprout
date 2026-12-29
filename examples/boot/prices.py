"""Serve local MCP clients over stdin and stdout."""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, PositiveInt
from fastsprout.interfaces.common import Console
from fastsprout.interfaces.mcp import MCP, mcp
from fastsprout.modular import Module


class OrderSchema(BaseSchema):
    quantity: PositiveInt


class PriceSchema(BaseSchema):
    total: int


@mcp
async def quote(request: OrderSchema) -> PriceSchema:
    """Calculate the total for an order."""
    return PriceSchema(total=request.quantity * 12)


boot = Boot(Console(MCP()), modules=(Module.from_namespace(__name__),))
