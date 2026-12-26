"""Deliver local events through asyncio.Queue and wait for queued work.

AsyncQueueBroker uses the same EventBus API without calling Bubus. Supply a
queue to configure its backlog. Events are taken in queue order; their handlers
can run concurrently. Queue.join waits until delivery finishes for queued events.
"""

import asyncio

from fastsprout.core import UUID
from fastsprout.interfaces.events import Event, EventBus, sub
from fastsprout.interfaces.events.backend.async_queue import AsyncQueueBroker


class OrderCreatedEvent(Event):
    order_id: int


async def main() -> None:
    queue = asyncio.Queue[UUID](maxsize=16)
    broker = AsyncQueueBroker(queue)
    try:
        bus = EventBus(broker)

        @sub(OrderCreatedEvent, bus=bus)
        async def handle(event: OrderCreatedEvent) -> OrderCreatedEvent:
            return event

        state = await bus.publish(OrderCreatedEvent(order_id=42))
        await queue.join()
        done, pending = await state.wait(OrderCreatedEvent)
        print("Handled orders:", [event.order_id for event in done])
        print("Pending handlers:", len(pending))
    finally:
        await broker.stop()


if __name__ == "__main__":
    asyncio.run(main())
