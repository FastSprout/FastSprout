from asyncio import Event as Signal
from asyncio import timeout
from contextlib import AbstractAsyncContextManager

import pytest
from faststream.rabbit import RabbitBroker
from testcontainers.community.rabbitmq import RabbitMqContainer

from fastsprout.interfaces.events import EventBus, EventState, sub
from fastsprout.interfaces.events.backend.implementation.transport_broker import (
    TransportBroker,
)
from fastsprout.interfaces.events.backend.rabbitmq import RabbitMQBroker
from fastsprout.testing.core import then, when
from fastsprout.testing.events import TestRabbitMQ
from fastsprout.testing.events.rabbitmq import rabbit_url
from tests.fastsprout.interfaces.events.backend.base_test_broker import (
    BaseTestBroker,
    MessageEvent,
)


@pytest.mark.integration
@pytest.mark.docker
class TestRabbitMQContext(BaseTestBroker):
    def make_broker(self) -> AbstractAsyncContextManager[TransportBroker]:
        return TestRabbitMQ()

    @when("one RabbitMQ adapter publishes to another adapter")
    async def remote_delivery(
        self,
    ) -> tuple[MessageEvent, MessageEvent, EventState[MessageEvent] | None]:
        container = RabbitMqContainer("rabbitmq:4.1.0-alpine")
        received: list[MessageEvent] = []
        delivered = Signal()
        async with TestRabbitMQ(container=container) as receiver:
            bus = EventBus(receiver)

            @sub(MessageEvent, bus=bus)
            async def handler(event: MessageEvent) -> None:
                received.append(event)
                delivered.set()

            await receiver.start()
            sender = RabbitMQBroker(RabbitBroker(rabbit_url(container)))
            try:
                event = MessageEvent(value=7)
                async with timeout(15):
                    state = await EventBus(sender).publish(event)
                    await state.wait()
                    await delivered.wait()
                remote = await bus.get(event)
                return event, received[0], remote
            finally:
                await sender.stop()

    @then("another adapter receives the same event ID over RabbitMQ")
    def test_remote_delivery(
        self,
        remote_delivery: tuple[
            MessageEvent, MessageEvent, EventState[MessageEvent] | None
        ],
    ) -> None:
        event, received, state = remote_delivery
        assert received.__event_id__ == event.__event_id__
        assert received.value == event.value
        assert state is not None
        assert state.event is received
