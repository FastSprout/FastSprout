"""Use one pricing action from REST, MCP and order events."""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, PositiveInt
from fastsprout.interfaces.common import Messaging, Network
from fastsprout.interfaces.events import Event, Events, event
from fastsprout.interfaces.mcp import MCP, mcp
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import BaseSettings, Module


class CatalogSettings(BaseSettings):
    unit_price: PositiveInt = 12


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
    request: QuoteRequestSchema, settings: CatalogSettings = Depends()
) -> QuoteSchema:
    """Calculate the total for an order."""
    return QuoteSchema(total=settings.unit_price * request.quantity)


network = Network(REST(), MCP())
boot = Boot(
    network,
    Messaging(Events()),
    modules=(Module.from_namespace(__name__, CatalogSettings),),
)
