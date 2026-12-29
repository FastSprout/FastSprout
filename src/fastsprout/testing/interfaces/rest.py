"""HTTP tests that run the ASGI lifespan without a listening socket."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from httpx import ASGITransport, AsyncClient
from starlette.applications import Starlette
from starlette.types import Receive, Scope, Send

__all__ = ["TestREST"]


@asynccontextmanager
async def rest_client(app: Starlette) -> AsyncIterator[AsyncClient]:
    """Keep the app's modules active until the test client closes."""
    async with app.router.lifespan_context(app) as state:

        async def application(
            scope: Scope, receive: Receive, send: Send
        ) -> None:
            scope["state"] = dict(state or {})
            await app(scope, receive, send)

        async with AsyncClient(
            transport=ASGITransport(app=application), base_url="http://test"
        ) as client:
            yield client


TestREST = rest_client
