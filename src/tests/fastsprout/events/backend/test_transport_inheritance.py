"""Publisher-only event history."""

from collections.abc import Awaitable, Callable

from fastsprout.events import Event, EventState
from fastsprout.events.backend.implementation.transport_broker import (
    EventMessage,
    TransportBroker,
)
from fastsprout.events.consts import DEFAULT_EVENT_HISTORY, EventHistory
from fastsprout.events.event import Eventable


class Child(Event): ...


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
