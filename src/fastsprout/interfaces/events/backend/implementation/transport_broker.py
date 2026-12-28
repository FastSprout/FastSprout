from abc import ABC, abstractmethod
from asyncio import Lock, Task
from collections.abc import Awaitable, Callable, Iterator
from uuid import UUID

from pydantic import TypeAdapter

from fastsprout.core import BaseSchema
from fastsprout.interfaces.events.backend.protocols.brokerable import (
    EventHandler,
)
from fastsprout.interfaces.events.consts import (
    DEFAULT_EVENT_HISTORY,
    EventHistory,
)
from fastsprout.interfaces.events.event import (
    Event,
    Eventable,
    EventState,
    ScheduleEvent,
    transport_projection,
)

from .in_memory_broker import InMemoryBroker

__all__ = ["EventMessage", "TransportBroker", "event_route", "event_types"]


class EventMessageSchema(BaseSchema):
    event_id: UUID
    payload: str
    event_types: tuple[str, ...] = ()


EventMessage = EventMessageSchema


def event_route(event_type: type[Eventable]) -> str:
    # Existing broker subscriptions use the original names of both base events.
    if event_type is Event or event_type is ScheduleEvent:
        return f"fastsprout.events.event.{event_type.__qualname__}"
    return f"{event_type.__module__}.{event_type.__qualname__}"


def event_types(event: Eventable) -> Iterator[type[Eventable]]:
    yield type(event)
    if isinstance(event, Event):
        for parent in type(event).__mro__[1:]:
            if issubclass(parent, Event):
                yield parent


def read_event(message: EventMessage, event_type: type[Event]) -> Event:
    if not message.event_types or message.event_types[0] == event_route(
        event_type
    ):
        return event_type.from_transport(message.payload, message.event_id)
    token = transport_projection.set(event_type)
    try:
        return event_type.from_transport(message.payload, message.event_id)
    finally:
        transport_projection.reset(token)


def handler_events(
    message: EventMessage,
    candidates: list[type[Event]],
    event: Event,
    registered: set[type[Event]],
) -> dict[type[Event], Event]:
    decoded = {type(event): event}
    result: dict[type[Event], Event] = {}
    for subscribed in registered:
        match = next(
            (
                candidate
                for candidate in candidates
                if issubclass(candidate, subscribed)
            ),
            None,
        )
        if match is not None:
            if match not in decoded:
                decoded[match] = read_event(message, match)
            result[subscribed] = decoded[match]
    return result


class TransportBroker(InMemoryBroker, ABC):
    """Keep EventState semantics while transporting events through a broker."""

    def __init__(
        self, *, history: EventHistory = DEFAULT_EVENT_HISTORY
    ) -> None:
        super().__init__(history=history)
        self.registered_events: set[type[Event]] = set()
        self.subscriptions: list[Callable[[], Awaitable[None]]] = []
        self.start_lock: Lock = Lock()
        self.connected: bool = False

    def subscribe[E: Event](
        self,
        event_type: type[E],
        handler: EventHandler[E],
    ) -> None:
        super().subscribe(event_type, handler)
        if event_type in self.registered_events:
            return

        async def receive(message: EventMessage) -> None:
            registered = {
                event_route(candidate): candidate
                for candidate in self.registered_events
            }
            candidates = [
                registered[name]
                for name in message.event_types
                if name in registered
            ]
            concrete = next(iter(candidates), event_type)
            if concrete is not event_type:
                return
            event = read_event(message, concrete)
            state = await self.get(event)
            if state is None:
                self.prepare(
                    EventState(event),
                    handler_events=handler_events(
                        message, candidates, event, self.registered_events
                    )
                    if candidates
                    else None,
                )
            await self.deliver(message.event_id, raise_errors=True)

        self.subscriptions.append(self.register(event_type, receive))
        self.registered_events.add(event_type)

    async def dispatch[E: Eventable](self, event_state: EventState[E]) -> None:
        await self.start()
        self.prepare(event_state)
        await self.publish(event_state)
        if self.tasks.get(event_state.event.__event_id__) == []:
            await self.deliver(event_state.event.__event_id__)

    async def start(self) -> None:
        async with self.start_lock:
            if not self.connected:
                await self.connect()
                self.connected = True
            while self.subscriptions:
                await self.subscriptions[0]()
                self.subscriptions.pop(0)

    def pending(self) -> list[Task[object]]:
        """Only deliveries received here can finish before disconnect."""
        return [
            task
            for key, batch in self.tasks.items()
            if key not in self.starts
            for task in batch
            if not task.done()
        ]

    async def publish[E: Eventable](self, state: EventState[E]) -> None:
        try:
            types = tuple(event_types(state.event))
            message = EventMessage(
                event_id=state.event.__event_id__,
                event_types=tuple(event_route(kind) for kind in types),
                payload=TypeAdapter(type(state.event))
                .dump_json(state.event)
                .decode(),
            )
            for event_type in types:
                await self.send(message, event_type)
        except BaseException:
            await super().retract(state)
            raise

    async def retract[E: Eventable](self, state: EventState[E]) -> bool:
        return False

    @abstractmethod
    def register(
        self,
        event_type: type[Event],
        handler: Callable[[EventMessage], Awaitable[None]],
    ) -> Callable[[], Awaitable[None]]: ...

    @abstractmethod
    async def connect(self) -> None: ...

    @abstractmethod
    async def send(
        self, message: EventMessage, event_type: type[Eventable]
    ) -> None: ...
