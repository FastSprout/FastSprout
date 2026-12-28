from collections.abc import Callable, Coroutine, Sequence
from datetime import timedelta
from functools import wraps
from typing import Protocol, cast, overload

from fastsprout.core import Depends
from fastsprout.core.action import (
    Actionable,
    NullableActionable,
    SequenceActionable,
    SequenceTriggerActionable,
    TriggerActionable,
)
from fastsprout.core.depends import DependsClass, inject_depends
from fastsprout.core.schema import Schema
from fastsprout.interfaces.common import Binding
from fastsprout.interfaces.common.declaration import prepare_action
from fastsprout.interfaces.events.backend.protocols.brokerable import (
    EventHandler,
)
from fastsprout.interfaces.events.bus import IN_MEMORY_EVENT_BUS, EventBus
from fastsprout.interfaces.events.event import Event, ScheduleEvent

__all__ = ["Subscription", "pub", "sub"]


class PubDecoratorable(Protocol):
    @overload
    def __call__[E: Event, R: Schema](
        self,
        func: Actionable[E, R],
    ) -> Actionable[E, R]: ...

    @overload
    def __call__[E: Event, R: Schema | None](
        self,
        func: NullableActionable[E, R],
    ) -> NullableActionable[E, R]: ...

    @overload
    def __call__[T: Event](
        self,
        func: TriggerActionable[T],
    ) -> TriggerActionable[T]: ...

    @overload
    def __call__[T: Event](
        self,
        func: SequenceTriggerActionable[T],
    ) -> SequenceTriggerActionable[T]: ...


class SchedulePubDecoratorable(Protocol):
    @overload
    def __call__[T: ScheduleEvent](
        self,
        func: TriggerActionable[T],
    ) -> TriggerActionable[T]: ...

    @overload
    def __call__[T: ScheduleEvent](
        self,
        func: SequenceTriggerActionable[T],
    ) -> SequenceTriggerActionable[T]: ...


class SubDecoratorable(Protocol):
    @overload
    def __call__[E: Event, R: Schema | None](
        self,
        func: NullableActionable[E, R],
    ) -> NullableActionable[E, R]: ...

    @overload
    def __call__[E: Event, R: Schema](
        self,
        func: SequenceActionable[E, R],
    ) -> SequenceActionable[E, R]: ...

    @overload
    def __call__[E: Event, R: Schema](
        self,
        func: Actionable[E, R],
    ) -> Actionable[E, R]: ...


async def emit_result(
    bus: EventBus, result: Schema | Sequence[Schema] | None
) -> None:
    if isinstance(result, Event):
        await bus.publish(result)
    elif isinstance(result, Sequence):
        events = tuple(item for item in result if isinstance(item, Event))
        if events:
            await bus.publish(*events)


@overload
def pub(
    *,
    bus: EventBus = Depends(),
    on: str | timedelta,
) -> SchedulePubDecoratorable: ...


@overload
def pub(*, bus: EventBus = Depends(), on: None = None) -> PubDecoratorable: ...


def pub(
    *,
    bus: EventBus = Depends(),
    on: str | timedelta | None = None,
) -> PubDecoratorable | SchedulePubDecoratorable:
    def wrapper[**P, R: Schema | Sequence[Schema] | None](
        func: Callable[P, Coroutine[object, object, R]],
    ) -> Callable[P, Coroutine[object, object, R]]:
        injected_func = inject_depends(func)

        @wraps(func)
        async def publish_result(*args: P.args, **kwargs: P.kwargs) -> R:
            selected_bus = (
                await inject_depends.aresolve(bus, EventBus)
                if isinstance(bus, DependsClass)
                else bus
            )
            result = await injected_func(*args, **kwargs)
            await emit_result(selected_bus, result)
            return result

        if on is not None:
            selected_bus = (
                inject_depends.resolve(bus, EventBus)
                if isinstance(bus, DependsClass)
                else bus
            )
            selected_bus.schedule(on, publish_result)

        return publish_result

    return cast(PubDecoratorable, wrapper)


class Subscription(Binding):
    def __init__(self, event_types: tuple[type[Event], ...]) -> None:
        self.event_types = event_types


def sub[T: Event](
    *event_types: type[T],
    bus: EventBus = Depends(),
) -> SubDecoratorable:
    def wrapper(func: EventHandler[T]) -> EventHandler[T]:
        selected_bus = (
            inject_depends.resolve(bus, EventBus)
            if isinstance(bus, DependsClass)
            else bus
        )
        injected_func = inject_depends(func)
        for event_type in event_types:
            selected_bus.subscribe(event_type, injected_func)
        if (
            isinstance(bus, DependsClass)
            and selected_bus is IN_MEMORY_EVENT_BUS
        ):
            return cast(
                EventHandler[T], prepare_action(func, Subscription(event_types))
            )
        return injected_func

    return cast(SubDecoratorable, wrapper)
