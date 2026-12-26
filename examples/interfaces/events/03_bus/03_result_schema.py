"""Wait for a receipt from one event while retaining other subscriber results.

Passing a schema to state.wait() selects matching results. Without a schema,
wait() returns every subscriber's result. A timeout leaves pending work running.
"""

import asyncio

from fastsprout.core import BaseSchema
from fastsprout.interfaces.events import Event, EventBus
from fastsprout.interfaces.events.backend.implementation import InMemoryBroker


class OrderCreatedEvent(Event):
    order_id: int


class ReceiptSchema(BaseSchema):
    number: str


async def issue_receipt(event: OrderCreatedEvent) -> ReceiptSchema:
    return ReceiptSchema(number=f"R-{event.order_id}")


async def audit(event: OrderCreatedEvent) -> str:
    return f"Order {event.order_id} recorded"


async def main() -> None:
    broker = InMemoryBroker()
    bus = EventBus(broker)
    bus.subscribe(OrderCreatedEvent, issue_receipt)
    bus.subscribe(OrderCreatedEvent, audit)
    try:
        state = await bus.publish(OrderCreatedEvent(order_id=42))
        receipts, _ = await state.wait(ReceiptSchema)
        for receipt in receipts:
            print(receipt.number)
        results, _ = await state.wait()
        print(f"Subscriber results: {len(results)}")
    finally:
        await broker.stop()


if __name__ == "__main__":
    asyncio.run(main())
