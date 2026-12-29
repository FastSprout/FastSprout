"""Discover a service tool and call it through Streamable HTTP in memory."""

import asyncio

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, PositiveInt
from fastsprout.interfaces.common import Network
from fastsprout.interfaces.mcp import MCP, mcp
from fastsprout.modular import Module
from fastsprout.testing.mcp import TestMCP


class OrderSchema(BaseSchema):
    quantity: PositiveInt


class PriceSchema(BaseSchema):
    total: int


@mcp
class PricesService:
    @action
    async def quote(self, request: OrderSchema) -> PriceSchema:
        """Calculate a price for the requested quantity."""
        return PriceSchema(total=12 * request.quantity)


network = Network(MCP())
boot = Boot(network, modules=(Module.from_namespace(__name__),))


async def main() -> None:
    async with TestMCP(network.asgi(boot)) as client:
        (tool,) = (await client.list_tools()).tools
        print(tool.description)
        result = await client.call_tool(tool.name, {"request": {"quantity": 3}})
        print(result.structuredContent)


if __name__ == "__main__":
    asyncio.run(main())
