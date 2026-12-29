"""Finish an order and its receipt before the command exits."""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.core.event import EventPublishable
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.interfaces.common import Console, Messaging
from fastsprout.interfaces.events import Event, EventBus, Events
from fastsprout.interfaces.events.backend.async_queue import AsyncQueueBroker
from fastsprout.interfaces.tui import TUI
from fastsprout.modular import Module


class OrderEvent(Event):
    order_id: int


class ReceiptEvent(Event):
    order_id: int


class OrderSchema(BaseSchema):
    order_id: int


async def print_receipt(event: ReceiptEvent) -> None:
    print(f"Receipt for order {event.order_id}")


def create_bus() -> EventBus:
    orders = AsyncQueueBroker()
    receipts = AsyncQueueBroker()
    bus = EventBus(orders, receipts)

    async def confirm(event: OrderEvent) -> None:
        await bus.publish(ReceiptEvent(order_id=event.order_id))

    orders.subscribe(OrderEvent, confirm)
    receipts.subscribe(ReceiptEvent, print_receipt)
    return bus


@cli
async def submit(
    request: OrderSchema, publisher: EventPublishable = Depends()
) -> OrderSchema:
    await publisher.publish(OrderEvent(order_id=request.order_id))
    return request


boot = Boot(
    Console(CLI(), TUI()),
    Messaging(Events(create_bus)),
    modules=(Module.from_namespace(__name__),),
)


if __name__ == "__main__":
    boot.launch()
