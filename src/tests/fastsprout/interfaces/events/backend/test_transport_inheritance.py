"""Transport delivery keeps the concrete event type across parent routes."""

from collections.abc import Awaitable, Callable
from typing import ClassVar, Self
from uuid import UUID

import pytest
from pydantic import ConfigDict

from fastsprout.interfaces.events import Event, EventState
from fastsprout.interfaces.events.backend.implementation.transport_broker import (
    EventMessage,
    TransportBroker,
    event_route,
    event_types,
)
from fastsprout.interfaces.events.consts import (
    DEFAULT_EVENT_HISTORY,
    EventHistory,
)
from fastsprout.interfaces.events.event import Eventable


class ParentEvent(Event): ...


class ChildEvent(ParentEvent): ...


class OtherParentEvent(Event): ...


class UnrelatedEvent(Event): ...


class MultipleChildEvent(ParentEvent, OtherParentEvent): ...


class StrictParentEvent(Event):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")
    parent_value: int


class StrictOtherParentEvent(Event):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")
    other_value: int


class StrictChildEvent(StrictParentEvent, StrictOtherParentEvent): ...


class CustomParentEvent(Event):
    calls: ClassVar[int] = 0

    @classmethod
    def from_transport(cls, payload: str, event_id: UUID) -> Self:
        cls.calls += 1
        return super().from_transport(payload, event_id)


class CustomChildEvent(CustomParentEvent): ...


class Transport(TransportBroker):
    def __init__(
        self, *, history: EventHistory = DEFAULT_EVENT_HISTORY
    ) -> None:
        super().__init__(history=history)
        self.receivers: dict[
            type[Event], Callable[[EventMessage], Awaitable[None]]
        ] = {}
        self.messages: list[EventMessage] = []

    def register(
        self,
        event_type: type[Event],
        handler: Callable[[EventMessage], Awaitable[None]],
    ) -> Callable[[], Awaitable[None]]:
        self.receivers[event_type] = handler

        async def subscribe() -> None:
            pass

        return subscribe

    async def connect(self) -> None:
        pass

    async def send(
        self, message: EventMessage, event_type: type[Eventable]
    ) -> None:
        self.messages.append(message)


@pytest.mark.parametrize(
    "order", [(ParentEvent, ChildEvent), (ChildEvent, ParentEvent)]
)
@pytest.mark.parametrize("history", [0, 1000])
async def test_parent_and_child_routes_deliver_once(
    order: tuple[type[Event], type[Event]], history: EventHistory
) -> None:
    # given
    broker = Transport(history=history)
    received: list[str] = []

    async def parent(event: ParentEvent) -> None:
        received.append("parent")

    async def child(event: ChildEvent) -> None:
        received.append("child")

    async def unrelated(event: UnrelatedEvent) -> None:
        pytest.fail("An unrelated handler received the event")

    broker.subscribe(ParentEvent, parent)
    broker.subscribe(ChildEvent, child)
    broker.subscribe(UnrelatedEvent, unrelated)
    event = ChildEvent()
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=(
            event_route(ChildEvent),
            event_route(ParentEvent),
            event_route(Event),
        ),
        payload=event.model_dump_json(),
    )

    # when
    for event_type in order:
        await broker.receivers[event_type](message)

    # then
    assert received == ["parent", "child"]
    await broker.stop()


async def test_publication_identifies_the_concrete_event_on_each_route() -> (
    None
):
    # given
    broker = Transport()

    # when
    await broker.dispatch(EventState(ChildEvent()))

    # then
    assert len(broker.messages) == 3
    assert all(
        message.event_types[0] == event_route(ChildEvent)
        for message in broker.messages
    )
    await broker.stop()


async def test_parent_only_subscriber_receives_child() -> None:
    # given
    broker = Transport(history=0)
    received: list[ParentEvent] = []

    async def parent(event: ParentEvent) -> None:
        received.append(event)

    broker.subscribe(ParentEvent, parent)
    event = ChildEvent()
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=(
            event_route(ChildEvent),
            event_route(ParentEvent),
            event_route(Event),
        ),
        payload=event.model_dump_json(),
    )

    # when
    await broker.receivers[ParentEvent](message)

    # then
    assert len(received) == 1
    assert received[0].__event_id__ == event.__event_id__
    await broker.stop()


async def test_parent_custom_decoder_receives_child() -> None:
    broker = Transport()
    received: list[CustomParentEvent] = []

    async def parent(event: CustomParentEvent) -> None:
        received.append(event)

    broker.subscribe(CustomParentEvent, parent)
    event = CustomChildEvent()
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=tuple(event_route(kind) for kind in event_types(event)),
        payload=event.model_dump_json(),
    )

    await broker.receivers[CustomParentEvent](message)

    assert CustomParentEvent.calls == 1
    assert [item.__event_id__ for item in received] == [event.__event_id__]
    await broker.stop()


@pytest.mark.parametrize("history", [0, 1000])
@pytest.mark.parametrize(
    "order", [(ParentEvent, OtherParentEvent), (OtherParentEvent, ParentEvent)]
)
async def test_multiple_parents_each_receive_event_once(
    history: EventHistory, order: tuple[type[Event], type[Event]]
) -> None:
    # given
    broker = Transport(history=history)
    received: list[str] = []

    async def parent(event: ParentEvent) -> None:
        received.append("parent")

    async def other(event: OtherParentEvent) -> None:
        assert isinstance(event, OtherParentEvent)
        received.append("other")

    broker.subscribe(ParentEvent, parent)
    broker.subscribe(OtherParentEvent, other)
    event = MultipleChildEvent()
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=tuple(
            event_route(kind)
            for kind in (
                MultipleChildEvent,
                ParentEvent,
                OtherParentEvent,
                Event,
            )
        ),
        payload=event.model_dump_json(),
    )

    # when
    for event_type in order:
        await broker.receivers[event_type](message)

    # then
    assert sorted(received) == ["other", "parent"]
    await broker.stop()


async def test_publisher_without_local_handlers_limits_history() -> None:
    # given
    broker = Transport(history=1)
    states = [EventState(ChildEvent()) for _ in range(3)]

    # when
    for state in states:
        await broker.dispatch(state)

    # then
    assert await broker.get(states[0].event) is None
    assert await broker.get(states[-1].event) is states[-1]
    await broker.stop()


async def test_multiple_strict_parents_receive_their_own_fields() -> None:
    # given
    broker = Transport()
    received: list[int] = []

    async def parent(event: StrictParentEvent) -> None:
        received.append(event.parent_value)

    async def other(event: StrictOtherParentEvent) -> None:
        received.append(event.other_value)

    broker.subscribe(StrictParentEvent, parent)
    broker.subscribe(StrictOtherParentEvent, other)
    event = StrictChildEvent(parent_value=1, other_value=2)
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=tuple(
            event_route(kind)
            for kind in (
                StrictChildEvent,
                StrictParentEvent,
                StrictOtherParentEvent,
                Event,
            )
        ),
        payload=event.model_dump_json(),
    )

    # when
    await broker.receivers[StrictParentEvent](message)
    await broker.receivers[StrictOtherParentEvent](message)

    # then
    assert sorted(received) == [1, 2]
    await broker.stop()
