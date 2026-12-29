from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from typing import Protocol, Unpack, overload, runtime_checkable

from typing_extensions import TypeVarTuple

from fastsprout.interfaces.events.event import (
    Event,
    Eventable,
    EventState,
    EventStatesGroup,
)

__all__ = ["Brokerable", "EventHandler", "ManagedBrokerable"]

type EventHandler[E: Event] = Callable[[E], Awaitable[object]]
ETs = TypeVarTuple("ETs", default=Unpack[tuple[Eventable, ...]])


@runtime_checkable
class Brokerable(Protocol):
    async def dispatch[E: Eventable](
        self, event_state: EventState[E]
    ) -> None: ...

    def subscribe[E: Event](
        self,
        event_type: type[E],
        handler: EventHandler[E],
    ) -> None: ...

    @overload
    async def get[E: Eventable](
        self, event_type: type[E], /
    ) -> AsyncIterator[EventState[E]]: ...
    @overload
    async def get[E: Eventable](self, event: E, /) -> EventState[E] | None: ...
    @overload
    async def get(self, /, *events: *ETs) -> EventStatesGroup[*ETs]: ...

    async def retract[E: Eventable](self, state: EventState[E]) -> bool: ...


@runtime_checkable
class ManagedBrokerable(Brokerable, Protocol):
    """Broker lifecycle required for Boot-managed subscriptions."""

    async def start(self) -> None: ...

    def pending(self) -> Sequence[Awaitable[object]]: ...

    async def drain(self) -> None: ...

    async def stop(self) -> None: ...
