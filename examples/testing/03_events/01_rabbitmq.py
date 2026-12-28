"""Deliver an EventBus event through a disposable RabbitMQ broker.

Run this example with Docker using pytest -m integration. Register
handlers before publishing; the adapter connects and starts consumers on
first dispatch. The context closes the adapter and removes the container.
EventState tracks results from this adapter's subscribers, not remote RPC
results. A published transport message cannot be retracted.
"""

from typing import AsyncIterator

from fastsprout.interfaces.events import Event, EventBus, sub
from fastsprout.interfaces.events.backend.rabbitmq import RabbitMQBroker
from fastsprout.testing.core import given, pytest, then, when
from fastsprout.testing.events import TestRabbitMQ


class OrderCreatedEvent(Event):
    order_id: int


@given("a RabbitMQ adapter backed by a disposable container")
async def broker() -> AsyncIterator[RabbitMQBroker]:
    async with TestRabbitMQ() as broker:
        yield broker


@when("an order event is published and its subscribers finish")
async def received_orders(broker: RabbitMQBroker) -> list[int]:
    bus = EventBus(broker)
    received: list[int] = []

    @sub(OrderCreatedEvent, bus=bus)
    async def handle(event: OrderCreatedEvent) -> None:
        received.append(event.order_id)

    state = await bus.publish(OrderCreatedEvent(order_id=42))
    await state.wait()
    return received


@pytest.mark.integration
@then("an order event reaches the registered handler")
def test_delivery(received_orders: list[int]) -> None:
    assert received_orders == [42]
