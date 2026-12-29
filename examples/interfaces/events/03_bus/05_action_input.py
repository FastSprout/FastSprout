"""Validate the payload as an action request and read the typed reply."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, PositiveInt
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.interfaces.common import Messaging
from fastsprout.interfaces.events import Event, EventBus, Events, event
from fastsprout.modular import Module


class OrderEvent(Event):
    quantity: int


class OrderSchema(BaseSchema):
    quantity: PositiveInt


class ReceiptSchema(BaseSchema):
    total: int


@event(OrderEvent)
async def confirm(request: OrderSchema) -> ReceiptSchema:
    return ReceiptSchema(total=12 * request.quantity)


@cli
async def submit(bus: EventBus = Depends()) -> None:
    state = await bus.publish(OrderEvent(quantity=3))
    receipts, _ = await state.wait(ReceiptSchema)
    for receipt in receipts:
        print(f"Order total: {receipt.total}")


async def main() -> None:
    orders = Module.from_namespace(__name__)
    command = CLI(args=["submit"])
    command.include(orders)
    messaging = Messaging(Events())
    messaging.include(orders)
    await Boot(command, messaging).run()


if __name__ == "__main__":
    asyncio.run(main())
