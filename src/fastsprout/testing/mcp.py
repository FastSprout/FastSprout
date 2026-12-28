"""Call a Network application's tools through the MCP client without a socket."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from httpx import ASGITransport, AsyncClient
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from starlette.applications import Starlette

__all__ = ["TestMCP"]


@asynccontextmanager
async def mcp_client(
    app: Starlette, *, prefix: str = "/mcp"
) -> AsyncIterator[ClientSession]:
    """Start the worker and initialize a Streamable HTTP client session."""
    url = f"http://127.0.0.1:8000{prefix.rstrip('/')}/"
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app)) as client,
        streamable_http_client(url, http_client=client) as (read, write, _),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        yield session


TestMCP = mcp_client
