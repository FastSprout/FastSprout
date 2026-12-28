"""Use the SDK in memory across two separate module lifetimes."""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.common import Network
from fastsprout.interfaces.mcp import MCP, mcp
from fastsprout.modular import Module
from fastsprout.testing.mcp import TestMCP


class StatusSchema(BaseSchema):
    ready: bool


@mcp
async def status() -> StatusSchema:
    return StatusSchema(ready=True)


async def test_restart() -> None:
    network = Network(MCP())
    boot = Boot(network, modules=(Module.from_namespace(__name__),))
    app = network.asgi(boot)
    for _ in range(2):
        async with TestMCP(app) as session:
            result = await session.call_tool("test-mcp.status", {})
            assert result.structuredContent == {"ready": True}
        assert not app.routes
