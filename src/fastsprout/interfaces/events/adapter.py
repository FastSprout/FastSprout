"""Activate event handlers with the other interfaces in a Boot worker."""

import asyncio
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import AsyncExitStack, asynccontextmanager

from fastsprout.core import DependencyInjector, FastSproutError, TypeAdapter
from fastsprout.core.event import EventPublishable
from fastsprout.interfaces.common import BoundAction, ModuleSelection
from fastsprout.interfaces.common.groups import includes
from fastsprout.interfaces.common.implementation.contract import action_contract
from fastsprout.interfaces.common.implementation.invocation import single_result

from .backend.protocols.brokerable import EventHandler, ManagedBrokerable
from .bus import EventBus
from .declaration import Subscription
from .event import Event

__all__ = ["Events"]


def subscriptions(action: BoundAction) -> tuple[type[Event], ...]:
    explicit = tuple(
        event
        for binding in action.bindings
        if isinstance(binding, Subscription)
        for event in binding.event_types
    )
    if explicit or not includes(action, "events"):
        return explicit
    params = tuple(action_contract(action).signature.parameters.values())
    if len(params) == 1:
        model = params[0].annotation
        if isinstance(model, type) and issubclass(model, Event):
            return (model,)
    return ()


def handler(action: BoundAction) -> EventHandler[Event]:
    contract = action_contract(action)
    invoke = single_result(action, contract)
    parameters = tuple(contract.signature.parameters.values())
    if not parameters:

        async def trigger(message: Event) -> object:
            return await invoke()

        return trigger
    if len(parameters) != 1:
        raise FastSproutError(f"Expected one event payload on {action.name}")
    parameter = parameters[0]
    adapter: TypeAdapter[object] = TypeAdapter(parameter.annotation)

    async def deliver(message: Event) -> object:
        model = parameter.annotation
        value = (
            message
            if isinstance(model, type) and isinstance(message, model)
            else adapter.validate_python(message.model_dump(), by_name=True)
        )
        return await invoke(**{parameter.name: value})

    return deliver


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
            for event_type in subscriptions(action):
                self.bus.subscribe(event_type, handler(action))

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
