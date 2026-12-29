"""Test multiple subscribers with the local Bubus-backed broker.

The given fixture owns the broker, when publishes an event and waits for its
subscribers, and then checks their results. Pytest closes the broker after
the assertion, including when the test fails. No Docker server is required.
"""

from typing import AsyncIterator

from fastsprout.interfaces.events import Event, EventBus, EventResult, sub
from fastsprout.interfaces.events.backend.in_memory import InMemoryBroker
from fastsprout.testing.core import given, then, when


class OrderCreatedEvent(Event):
    order_id: int


@given("a local in-memory broker")
async def broker() -> AsyncIterator[InMemoryBroker]:
    broker = InMemoryBroker()
    try:
        yield broker
    finally:
        await broker.stop()


@when("two subscribers handle an order event")
async def handled_orders(
    broker: InMemoryBroker,
) -> EventResult[OrderCreatedEvent, OrderCreatedEvent]:
    bus = EventBus(broker)

    @sub(OrderCreatedEvent, bus=bus)
    async def first(event: OrderCreatedEvent) -> OrderCreatedEvent:
        return event

    @sub(OrderCreatedEvent, bus=bus)
    async def second(event: OrderCreatedEvent) -> OrderCreatedEvent:
        return OrderCreatedEvent(order_id=event.order_id + 1)

    state = await bus.publish(OrderCreatedEvent(order_id=42))
    return await state.wait(OrderCreatedEvent)


@then("both subscriber results are available")
def test_subscriber_results(
    handled_orders: EventResult[OrderCreatedEvent, OrderCreatedEvent],
) -> None:
    done, pending = handled_orders
    assert sorted(event.order_id for event in done) == [42, 43]
    assert pending == []
