"""Collect subscriber results from the local Bubus-backed broker.

InMemoryBroker is the default EventBus backend. It delivers events in the
current process without an external server. Waiting on the published state
collects all subscriber results.
"""

import asyncio

from fastsprout.interfaces.events import Event, EventBus, sub
from fastsprout.interfaces.events.backend.in_memory import InMemoryBroker


class OrderCreatedEvent(Event):
    order_id: int


async def main() -> None:
    broker = InMemoryBroker()
    try:
        bus = EventBus(broker)

        @sub(OrderCreatedEvent, bus=bus)
        async def handle(event: OrderCreatedEvent) -> OrderCreatedEvent:
            return event

        state = await bus.publish(OrderCreatedEvent(order_id=42))
        done, pending = await state.wait(OrderCreatedEvent)
        print("Handled orders:", [event.order_id for event in done])
        print("Pending handlers:", len(pending))
    finally:
        await broker.stop()


if __name__ == "__main__":
    asyncio.run(main())
