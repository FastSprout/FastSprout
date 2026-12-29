from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import ClassVar
from uuid import uuid4

import pytest
from faststream.kafka import KafkaBroker as KafkaClient
from faststream.kafka import TestKafkaBroker as KafkaHarness
from faststream.nats import NatsBroker as NATSClient
from faststream.nats import TestNatsBroker as NATSHarness
from faststream.rabbit import RabbitBroker as RabbitClient
from faststream.rabbit import TestRabbitBroker as RabbitHarness
from pydantic import ConfigDict

from fastsprout.core import BaseSchema
from fastsprout.interfaces.events import (
    Event,
    EventResult,
    EventState,
    ScheduleEvent,
)
from fastsprout.interfaces.events.backend.implementation.transport_broker import (
    EventMessage,
    TransportBroker,
    event_route,
    event_types,
)
from fastsprout.interfaces.events.backend.kafka import KafkaBroker
from fastsprout.interfaces.events.backend.nats import NATSBroker
from fastsprout.interfaces.events.backend.rabbitmq import RabbitMQBroker
from fastsprout.testing.core import given, then, when


class NotificationEvent(Event):
    text: str


class MessageEvent(NotificationEvent): ...


class StrictNotificationEvent(Event):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")
    text: str


class StrictMessageEvent(StrictNotificationEvent):
    detail: str


class ReplySchema(BaseSchema):
    text: str


def test_non_model_event_exposes_only_its_own_type() -> None:
    class ExternalEvent:
        __event_id__ = uuid4()

    assert list(event_types(ExternalEvent())) == [ExternalEvent]


def test_broker_topics_survive_the_interface_move() -> None:
    assert event_route(Event) == "fastsprout.events.event.Event"
    assert event_route(ScheduleEvent) == "fastsprout.events.event.ScheduleEvent"
    assert event_route(MessageEvent) == f"{__name__}.MessageEvent"


class BaseTestTransport:
    def make_broker(self) -> AbstractAsyncContextManager[TransportBroker]:
        raise NotImplementedError

    @given("a transport adapter using the SDK's in-process test broker")
    async def broker(self) -> AsyncIterator[TransportBroker]:
        async with self.make_broker() as broker:
            yield broker

    @given("a recorder of event IDs received by the subscriber")
    def received(self) -> list[MessageEvent]:
        return []

    @when("a transported message reaches a successful or failing subscriber")
    async def delivered(
        self, broker: TransportBroker, received: list[MessageEvent], fail: bool
    ) -> tuple[EventResult[MessageEvent, ReplySchema], ValueError | None]:
        async def handler(event: MessageEvent) -> ReplySchema:
            received.append(event)
            if fail:
                raise ValueError("Rejected")
            return ReplySchema(text=event.text.upper())

        async def ignore(event: Event) -> None:
            pass

        broker.subscribe(MessageEvent, handler)
        broker.subscribe(MessageEvent, handler)
        broker.subscribe(NotificationEvent, ignore)
        broker.subscribe(Event, ignore)
        event = MessageEvent(text="hello")
        state = EventState(event)
        error: ValueError | None = None
        try:
            await broker.dispatch(state)
        except ValueError as rejected:
            error = rejected
        return await state.wait(ReplySchema), error

    @pytest.mark.parametrize("fail", [False, True])
    @then(
        "transport delivery preserves results and propagates subscriber failures"
    )
    def test_delivery(
        self,
        delivered: tuple[
            EventResult[MessageEvent, ReplySchema], ValueError | None
        ],
        received: list[MessageEvent],
        fail: bool,
    ) -> None:
        result, error = delivered
        successful, pending = result
        assert len(received) == 2
        assert all(
            event.__event_id__ == result.state.event.__event_id__
            for event in received
        )
        assert pending == []
        if fail:
            assert isinstance(error, ValueError)
        else:
            assert error is None
            assert [reply.text for reply in successful] == ["HELLO", "HELLO"]

    @when("an adapter uses a caller-provided subscriber factory")
    async def custom_subscription(self, broker: TransportBroker) -> list[str]:
        if not isinstance(broker, KafkaBroker | NATSBroker | RabbitMQBroker):
            raise TypeError("Expected a FastStream adapter")
        calls: list[str] = []

        async def handler(message: EventMessage) -> None:
            calls.append(message.payload)

        def subscribe(
            event_type: type[Event],
            receive: Callable[[EventMessage], Awaitable[None]],
        ) -> Callable[[], Awaitable[None]]:
            calls.append(event_type.__name__)

            async def start() -> None:
                await receive(
                    EventMessage(event_id=uuid4(), payload="configured")
                )

            return start

        broker.subscription = subscribe
        await broker.register(MessageEvent, handler)()
        return calls

    @then("the subscriber factory receives the event type and handler")
    def test_custom_subscription(self, custom_subscription: list[str]) -> None:
        assert custom_subscription == ["MessageEvent", "configured"]

    @when("the transport receives an event published outside this broker")
    async def external_delivery(
        self, broker: TransportBroker, received: list[MessageEvent]
    ) -> tuple[EventResult[MessageEvent, ReplySchema], bool]:
        async def handler(event: MessageEvent) -> ReplySchema:
            received.append(event)
            return ReplySchema(text=event.text.upper())

        broker.subscribe(MessageEvent, handler)
        await broker.start()
        event = MessageEvent(text="external")
        await broker.send(
            EventMessage(
                event_id=event.__event_id__, payload=event.model_dump_json()
            ),
            MessageEvent,
        )
        state = await broker.get(event)
        if state is None:
            raise LookupError("Transport did not register the received event")
        return await state.wait(ReplySchema), await broker.retract(state)

    @then("external events acquire local state and cannot be retracted")
    def test_external_delivery(
        self,
        external_delivery: tuple[EventResult[MessageEvent, ReplySchema], bool],
        received: list[MessageEvent],
    ) -> None:
        result, retracted = external_delivery
        successful, pending = result
        assert successful == [ReplySchema(text="EXTERNAL")]
        assert pending == []
        assert [event.__event_id__ for event in received] == [
            result.state.event.__event_id__
        ]
        assert not retracted

    @when("a transported child reaches its parent and child routes")
    async def inherited_delivery(
        self, broker: TransportBroker, register_child: bool
    ) -> list[str]:
        received: list[str] = []

        async def parent(event: StrictNotificationEvent) -> None:
            received.append(event.text)

        async def child(event: StrictMessageEvent) -> None:
            received.append(event.detail)

        broker.subscribe(StrictNotificationEvent, parent)
        if register_child:
            broker.subscribe(StrictMessageEvent, child)
        await broker.start()
        event = StrictMessageEvent(text="parent", detail="child")
        message = EventMessage(
            event_id=event.__event_id__,
            payload=event.model_dump_json(),
            event_types=tuple(event_route(kind) for kind in event_types(event)),
        )
        routes = (
            (StrictNotificationEvent, StrictMessageEvent)
            if register_child
            else (StrictNotificationEvent,)
        )
        for kind in routes:
            await broker.send(message, kind)
        return received

    @pytest.mark.parametrize("register_child", [False, True])
    @then("each matching handler receives the event once")
    def test_inherited_delivery(
        self, inherited_delivery: list[str], register_child: bool
    ) -> None:
        assert inherited_delivery == (
            ["parent", "child"] if register_child else ["parent"]
        )


class TestKafka(BaseTestTransport):
    @asynccontextmanager
    async def make_broker(self) -> AsyncIterator[KafkaBroker]:
        native = KafkaClient()
        async with KafkaHarness(native, connect_only=False):
            broker = KafkaBroker(native)
            try:
                yield broker
            finally:
                await broker.stop()


class TestNATS(BaseTestTransport):
    @asynccontextmanager
    async def make_broker(self) -> AsyncIterator[NATSBroker]:
        native = NATSClient()
        async with NATSHarness(native, connect_only=False):
            broker = NATSBroker(native)
            try:
                yield broker
            finally:
                await broker.stop()


class TestRabbitMQ(BaseTestTransport):
    @asynccontextmanager
    async def make_broker(self) -> AsyncIterator[RabbitMQBroker]:
        native = RabbitClient()
        async with RabbitHarness(native, connect_only=False):
            broker = RabbitMQBroker(native)
            try:
                yield broker
            finally:
                await broker.stop()
