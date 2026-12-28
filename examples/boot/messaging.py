"""Publish an order from REST and handle it in the same worker."""

from fastsprout.boot import Boot
from fastsprout.core import Depends
from fastsprout.core.event import EventPublishable
from fastsprout.interfaces.common import Messaging, Network
from fastsprout.interfaces.events import Event, Events, sub
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Module


class OrderEvent(Event):
    quantity: int


@sub(OrderEvent)
async def record(event: OrderEvent) -> None:
    print(f"Ordered {event.quantity} items")


@rest.post()
async def submit(
    request: OrderEvent, publisher: EventPublishable = Depends()
) -> OrderEvent:
    await publisher.publish(request)
    return request


network = Network(REST())
boot = Boot(
    network, Messaging(Events()), modules=(Module.from_namespace(__name__),)
)
