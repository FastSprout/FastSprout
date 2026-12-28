"""Test local event delivery through an asyncio queue.

Supply a queue to the broker in given. The when step publishes an event and
waits for queue.join; then checks the subscriber result. This uses the same
typed pytest phases as the container examples, without requiring Docker.
"""

from asyncio import Queue
from typing import AsyncIterator

from fastsprout.core import UUID
from fastsprout.interfaces.events import Event, EventBus, EventResult, sub
from fastsprout.interfaces.events.backend.async_queue import AsyncQueueBroker
from fastsprout.testing.core import given, then, when


class OrderCreatedEvent(Event):
    order_id: int


@given("a local broker with a configured asyncio queue")
async def broker() -> AsyncIterator[AsyncQueueBroker]:
    broker = AsyncQueueBroker(Queue[UUID](maxsize=2))
    try:
        yield broker
    finally:
        await broker.stop()


@when("an order event finishes delivery through the queue")
async def handled_order(
    broker: AsyncQueueBroker,
) -> EventResult[OrderCreatedEvent, OrderCreatedEvent]:
    bus = EventBus(broker)

    @sub(OrderCreatedEvent, bus=bus)
    async def handle(event: OrderCreatedEvent) -> OrderCreatedEvent:
        return event

    state = await bus.publish(OrderCreatedEvent(order_id=42))
    await broker.queue.join()
    return await state.wait(OrderCreatedEvent)


@then("the queued order has a completed subscriber result")
def test_queue_delivery(
    handled_order: EventResult[OrderCreatedEvent, OrderCreatedEvent],
) -> None:
    done, pending = handled_order
    assert [event.order_id for event in done] == [42]
    assert pending == []
