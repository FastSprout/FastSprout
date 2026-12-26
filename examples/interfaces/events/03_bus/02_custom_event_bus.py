"""Use a Bubus-backed bus through a Depends provider override."""

import asyncio

from fastsprout.core import inject_depends
from fastsprout.interfaces.events import Event, EventBus, pub, sub
from fastsprout.interfaces.events.backend.implementation import InMemoryBroker


class GreetingEvent(Event):
    name: str


bus = EventBus(InMemoryBroker())
inject_depends.dependency_overrides[EventBus] = lambda: bus


@sub(GreetingEvent)
async def greet(event: GreetingEvent) -> None:
    print(f"Hello, {event.name}!")


@pub()
async def make_greeting() -> GreetingEvent:
    return GreetingEvent(name="FastSprout")


async def main() -> None:
    try:
        event = await make_greeting()
        state = await bus.get(event)
        assert state is not None
        await state.wait()
    finally:
        del inject_depends.dependency_overrides[EventBus]


asyncio.run(main())
