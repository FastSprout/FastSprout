"""Activate event handlers with the other interfaces in a Boot worker."""

import asyncio
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import AsyncExitStack, asynccontextmanager
from typing import cast

from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.event import EventPublishable
from fastsprout.interfaces.common import BoundAction, ModuleSelection

from .backend.protocols.brokerable import EventHandler, ManagedBrokerable
from .bus import EventBus
from .decorators import Subscription
from .event import Event

__all__ = ["Events"]


class Events:
    """Supply a fresh event bus for each activation."""

    def __init__(self, factory: Callable[[], EventBus] = EventBus) -> None:
        self.factory = factory

    def session(self) -> "EventSession":
        return EventSession(self.factory())


class EventSession(ModuleSelection):
    def __init__(self, bus: EventBus) -> None:
        super().__init__()
        self.bus = bus

    def configure(self, injector: DependencyInjector) -> None:
        if EventBus in injector.dependency_providers:
            raise FastSproutError(
                "Only one Messaging group can provide EventBus"
            )
        injector.dependency_providers[EventBus] = lambda: self.bus
        injector.dependency_providers[EventPublishable] = lambda: self.bus

    def register(self, actions: tuple[BoundAction, ...]) -> None:
        for action in actions:
            for binding in action.bindings:
                if isinstance(binding, Subscription):
                    for event_type in binding.event_types:
                        self.bus.subscribe(
                            event_type, cast(EventHandler[Event], action.action)
                        )

    @asynccontextmanager
    async def subscribe(
        self, actions: tuple[BoundAction, ...]
    ) -> AsyncIterator[None]:
        brokers: list[ManagedBrokerable] = []
        for broker in self.bus.brokers:
            if not isinstance(broker, ManagedBrokerable):
                raise FastSproutError(
                    "Messaging requires pending, start, drain and stop"
                )
            brokers.append(broker)
        self.register(actions)
        async with AsyncExitStack() as stack:
            started: list[ManagedBrokerable] = []
            try:
                for managed in brokers:
                    stack.push_async_callback(managed.stop)
                    await managed.start()
                    started.append(managed)
                async with self.bus.scheduler():
                    yield
            finally:
                await drain_all(started)

    async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
        await asyncio.Future[None]()


async def drain_all(brokers: list[ManagedBrokerable]) -> None:
    while True:
        await asyncio.gather(*(broker.drain() for broker in brokers))
        if not any(broker.pending() for broker in brokers):
            return
