"""Call tools through the MCP SDK against a shared ASGI lifespan."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from httpx import ASGITransport, AsyncClient
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError, PositiveInt
from fastsprout.interfaces.common import BoundAction, Messaging, Network
from fastsprout.interfaces.events import Event, EventBus, Events, event
from fastsprout.interfaces.mcp import MCP, mcp
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import BaseSettings, Module

from . import warehouse


class PricingSettings(BaseSettings):
    rate: int


class OrderEvent(Event):
    quantity: int


class QuoteRequestSchema(BaseSchema):
    quantity: PositiveInt


class QuoteSchema(BaseSchema):
    total: int


@rest.post()
@mcp
@event(OrderEvent)
async def quote(
    request: QuoteRequestSchema, settings: PricingSettings = Depends()
) -> QuoteSchema:
    """Calculate a quote."""
    if request.quantity == 9:
        raise FastSproutError("Out of stock")
    return QuoteSchema(total=settings.rate * request.quantity)


@mcp
class InventoryService:
    @mcp
    async def available(self) -> QuoteSchema:
        return QuoteSchema(total=10)


@rest.query
async def private_stock() -> QuoteSchema:
    return QuoteSchema(total=11)


@asynccontextmanager
async def connect(client: AsyncClient) -> AsyncIterator[ClientSession]:
    async with (
        streamable_http_client(
            "http://127.0.0.1:8000/tools/", http_client=client
        ) as (read, write, _),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        yield session


async def test_shared_activation() -> None:
    bus = EventBus()
    mount = MCP(prefix="/tools")
    network = Network(REST(), mount)
    settings = PricingSettings(rate=5)
    module = Module.from_namespace(__name__, settings)
    mount.include(module)
    boot = Boot(
        network,
        Messaging(Events(lambda: bus)),
        modules=(module, Module.from_namespace(warehouse.__name__)),
    )
    app = network.asgi(boot)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://127.0.0.1:8000"
        ) as client,
        connect(client) as session,
    ):
        assert (await client.get("/api/warehouse/v0/count")).json() == {
            "count": 42
        }
        tools = (await session.list_tools()).tools
        assert {tool.name for tool in tools} == {
            "test-http.quote",
            "test-http.inventory",
        }
        tool = next(item for item in tools if item.name.endswith(".quote"))
        assert tool.description == "Calculate a quote."
        assert list(tool.inputSchema["properties"]) == ["request"]
        result = await session.call_tool(
            tool.name, {"request": {"quantity": 3}}
        )
        response = await client.post(
            "/api/test-http/v0/quote", json={"quantity": 3}
        )
        assert result.structuredContent == response.json() == {"total": 15}
        state = await bus.publish(OrderEvent(quantity=3))
        done, pending = await state.wait(QuoteSchema, timeout=2)
        assert done == [QuoteSchema(total=15)] and not pending
        for quantity in (0, 9):
            failed = await session.call_tool(
                tool.name, {"request": {"quantity": quantity}}
            )
            assert failed.isError
            state = await bus.publish(OrderEvent(quantity=quantity))
            result_event = await state.wait(timeout=2)
            assert result_event.errors
        stock = await session.call_tool("test-http.inventory", {})
        assert stock.structuredContent == {"total": 10}


def test_duplicate_registration() -> None:
    item = BoundAction(quote, "quote", (), (mcp,))
    with pytest.raises(FastSproutError, match="duplicate MCP tool"):
        MCP().build_asgi((item, item))
