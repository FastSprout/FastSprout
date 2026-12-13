"""Transport delivery keeps the concrete event type across parent routes."""

from collections.abc import Awaitable, Callable
from typing import ClassVar, Self
from uuid import UUID, uuid4

import pytest
from pydantic import ConfigDict

from fastsprout.events import Event, EventState
from fastsprout.events.backend.implementation.transport_broker import (
    EventMessage,
    TransportBroker,
    event_route,
    event_types,
)
from fastsprout.events.consts import DEFAULT_EVENT_HISTORY, EventHistory
from fastsprout.events.event import Eventable


class Parent(Event): ...


class Child(Parent): ...


class OtherParent(Event): ...


class Unrelated(Event): ...


class MultipleChild(Parent, OtherParent): ...


class StrictParent(Event):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")
    parent_value: int


class StrictOtherParent(Event):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")
    other_value: int


class StrictChild(StrictParent, StrictOtherParent): ...


class CustomParent(Event):
    calls: ClassVar[int] = 0

    @classmethod
    def from_transport(cls, payload: str, event_id: UUID) -> Self:
        cls.calls += 1
        return super().from_transport(payload, event_id)


class CustomChild(CustomParent): ...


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


@pytest.mark.parametrize("order", [(Parent, Child), (Child, Parent)])
@pytest.mark.parametrize("history", [0, 1000])
async def test_parent_and_child_routes_deliver_once(
    order: tuple[type[Event], type[Event]], history: EventHistory
) -> None:
    # given
    broker = Transport(history=history)
    received: list[str] = []

    async def parent(event: Parent) -> None:
        received.append("parent")

    async def child(event: Child) -> None:
        received.append("child")

    async def unrelated(event: Unrelated) -> None:
        pytest.fail("An unrelated handler received the event")

    broker.subscribe(Parent, parent)
    broker.subscribe(Child, child)
    broker.subscribe(Unrelated, unrelated)
    event = Child()
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=(
            event_route(Child),
            event_route(Parent),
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
    await broker.dispatch(EventState(Child()))

    # then
    assert len(broker.messages) == 3
    assert all(
        message.event_types[0] == event_route(Child)
        for message in broker.messages
    )
    await broker.stop()


async def test_parent_only_subscriber_receives_child() -> None:
    # given
    broker = Transport(history=0)
    received: list[Parent] = []

    async def parent(event: Parent) -> None:
        received.append(event)

    broker.subscribe(Parent, parent)
    event = Child()
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=(
            event_route(Child),
            event_route(Parent),
            event_route(Event),
        ),
        payload=event.model_dump_json(),
    )

    # when
    await broker.receivers[Parent](message)

    # then
    assert len(received) == 1
    assert received[0].__event_id__ == event.__event_id__
    await broker.stop()


async def test_parent_custom_decoder_receives_child() -> None:
    broker = Transport()
    received: list[CustomParent] = []

    async def parent(event: CustomParent) -> None:
        received.append(event)

    broker.subscribe(CustomParent, parent)
    event = CustomChild()
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=tuple(event_route(kind) for kind in event_types(event)),
        payload=event.model_dump_json(),
    )

    await broker.receivers[CustomParent](message)

    assert CustomParent.calls == 1
    assert [item.__event_id__ for item in received] == [event.__event_id__]
    await broker.stop()


def test_non_model_event_exposes_only_its_own_type() -> None:
    class ExternalEvent:
        __event_id__ = uuid4()

    assert list(event_types(ExternalEvent())) == [ExternalEvent]


@pytest.mark.parametrize("history", [0, 1000])
@pytest.mark.parametrize(
    "order", [(Parent, OtherParent), (OtherParent, Parent)]
)
async def test_multiple_parents_each_receive_event_once(
    history: EventHistory, order: tuple[type[Event], type[Event]]
) -> None:
    # given
    broker = Transport(history=history)
    received: list[str] = []

    async def parent(event: Parent) -> None:
        received.append("parent")

    async def other(event: OtherParent) -> None:
        assert isinstance(event, OtherParent)
        received.append("other")

    broker.subscribe(Parent, parent)
    broker.subscribe(OtherParent, other)
    event = MultipleChild()
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=tuple(
            event_route(kind)
            for kind in (MultipleChild, Parent, OtherParent, Event)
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
    states = [EventState(Child()) for _ in range(3)]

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

    async def parent(event: StrictParent) -> None:
        received.append(event.parent_value)

    async def other(event: StrictOtherParent) -> None:
        received.append(event.other_value)

    broker.subscribe(StrictParent, parent)
    broker.subscribe(StrictOtherParent, other)
    event = StrictChild(parent_value=1, other_value=2)
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=tuple(
            event_route(kind)
            for kind in (StrictChild, StrictParent, StrictOtherParent, Event)
        ),
        payload=event.model_dump_json(),
    )

    # when
    await broker.receivers[StrictParent](message)
    await broker.receivers[StrictOtherParent](message)

    # then
    assert sorted(received) == [1, 2]
    await broker.stop()
