import os
from asyncio import Event as Signal
from asyncio import sleep, timeout
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import ClassVar
from uuid import uuid4

import pytest
from aiokafka import AIOKafkaConsumer, TopicPartition
from aiokafka.structs import ConsumerRecord
from faststream.kafka import KafkaBroker as KafkaClient
from faststream.nats import NatsBroker as NATSClient
from faststream.rabbit import RabbitBroker as RabbitClient
from pydantic import ConfigDict

from fastsprout.interfaces.events import Event, EventBus, EventState, sub
from fastsprout.interfaces.events.backend.implementation.transport_broker import (
    EventMessage,
    TransportBroker,
    event_route,
)
from fastsprout.interfaces.events.backend.kafka import KafkaBroker
from fastsprout.interfaces.events.backend.nats import NATSBroker
from fastsprout.interfaces.events.backend.rabbitmq import RabbitMQBroker
from fastsprout.interfaces.events.event import Eventable
from fastsprout.testing.core import then, when
from tests.services import wait_for_service

from .base_test_broker import BaseTestBroker, MessageEvent


class ParentEvent(Event):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")
    value: int


class ChildEvent(ParentEvent):
    detail: str


def unique_route() -> Callable[[type[Eventable]], str]:
    prefix = uuid4().hex

    def topic(event: type[Eventable]) -> str:
        return f"{prefix}.{event_route(event)}"

    return topic


@asynccontextmanager
async def broker_service[B: TransportBroker](broker: B) -> AsyncIterator[B]:
    try:
        await wait_for_service(broker.start)
        yield broker
    finally:
        await broker.stop()


class BaseTestBrokerService(BaseTestBroker):
    def make_service(
        self, route: Callable[[type[Eventable]], str]
    ) -> TransportBroker:
        raise NotImplementedError

    def make_broker(self) -> AbstractAsyncContextManager[TransportBroker]:
        return broker_service(self.make_service(unique_route()))

    @when("one adapter publishes to another over the service")
    async def remote_delivery(
        self,
    ) -> tuple[MessageEvent, MessageEvent, EventState[MessageEvent] | None]:
        route = unique_route()
        received: list[MessageEvent] = []
        delivered = Signal()
        async with broker_service(self.make_service(route)) as receiver:
            bus = EventBus(receiver)

            @sub(MessageEvent, bus=bus)
            async def handler(event: MessageEvent) -> None:
                received.append(event)
                delivered.set()

            await receiver.start()
            async with broker_service(self.make_service(route)) as sender:
                event = MessageEvent(value=7)
                async with timeout(30):
                    state = await EventBus(sender).publish(event)
                    await state.wait()
                    await delivered.wait()
                return event, received[0], await bus.get(event)

    @then("separate adapters preserve the event ID and payload")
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

    @when("a child event reaches a parent and optionally a child subscriber")
    async def inherited_delivery(
        self, with_child: bool
    ) -> tuple[ChildEvent, list[ParentEvent], list[ChildEvent]]:
        route = unique_route()
        parents: list[ParentEvent] = []
        children: list[ChildEvent] = []
        delivered = Signal()

        async def parent(event: ParentEvent) -> None:
            parents.append(event)
            if not with_child:
                delivered.set()

        async def child(event: ChildEvent) -> None:
            children.append(event)
            delivered.set()

        async with broker_service(self.make_service(route)) as receiver:
            receiver.subscribe(ParentEvent, parent)
            if with_child:
                receiver.subscribe(ChildEvent, child)
            await receiver.start()
            async with broker_service(self.make_service(route)) as sender:
                async with timeout(30):
                    event = ChildEvent(value=7, detail="child")
                    state = await EventBus(sender).publish(event)
                    await state.wait()
                    await delivered.wait()
                    await sleep(0.1)
        return event, parents, children

    @pytest.mark.parametrize("with_child", [False, True])
    @then("each subscriber receives the inherited event once")
    def test_inherited_delivery(
        self,
        inherited_delivery: tuple[
            ChildEvent, list[ParentEvent], list[ChildEvent]
        ],
        with_child: bool,
    ) -> None:
        event, parents, children = inherited_delivery
        assert [event.value for event in parents] == [7]
        assert [event.detail for event in children] == (
            ["child"] if with_child else []
        )
        assert all(
            received.__event_id__ == event.__event_id__
            for received in (*parents, *children)
        )


@pytest.mark.integration
class TestKafkaService(BaseTestBrokerService):
    def make_service(
        self, route: Callable[[type[Eventable]], str]
    ) -> KafkaBroker:
        return KafkaBroker(
            KafkaClient(os.environ["TEST_SERVICE_URL"]),
            route=route,
            group_id=f"fastsprout-{uuid4().hex}",
        )

    @when("a native Kafka consumer reads and commits a service message")
    async def native_delivery(
        self,
        broker: TransportBroker,
    ) -> tuple[MessageEvent, ConsumerRecord[bytes, bytes], int | None]:
        assert isinstance(broker, KafkaBroker)
        event = MessageEvent(value=7)
        state = await EventBus(broker).publish(event)
        await state.wait()
        consumer = AIOKafkaConsumer(
            broker.route(MessageEvent),
            bootstrap_servers=os.environ["TEST_SERVICE_URL"],
            group_id=f"native-{uuid4().hex}",
            auto_offset_reset="earliest",
            enable_auto_commit=False,
        )
        try:
            async with timeout(30):
                await consumer.start()
                record = await consumer.getone()
                partition = TopicPartition(
                    broker.route(MessageEvent), record.partition
                )
                await consumer.commit()
                return event, record, await consumer.committed(partition)
        finally:
            await consumer.stop()

    @then("native consumers preserve Kafka keys, partitions and offsets")
    def test_native_consumer(
        self,
        native_delivery: tuple[
            MessageEvent, ConsumerRecord[bytes, bytes], int | None
        ],
    ) -> None:
        event, record, committed = native_delivery
        assert record.value is not None
        message = EventMessage.model_validate_json(record.value)
        assert message.event_id == event.__event_id__
        assert record.key == event.__event_id__.bytes
        assert committed == record.offset + 1


@pytest.mark.integration
class TestNATSService(BaseTestBrokerService):
    def make_service(
        self, route: Callable[[type[Eventable]], str]
    ) -> NATSBroker:
        return NATSBroker(
            NATSClient(os.environ["TEST_SERVICE_URL"]), route=route
        )


@pytest.mark.integration
class TestRabbitMQService(BaseTestBrokerService):
    def make_service(
        self, route: Callable[[type[Eventable]], str]
    ) -> RabbitMQBroker:
        return RabbitMQBroker(
            RabbitClient(os.environ["TEST_SERVICE_URL"]), route=route
        )
