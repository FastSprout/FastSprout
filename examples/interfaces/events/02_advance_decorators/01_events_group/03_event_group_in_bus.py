"""Publish an event group and consume its completed states."""

import asyncio

from fastsprout.interfaces.events import Event, EventBus, sub
from fastsprout.interfaces.events.event import EventResult

bus = EventBus()


class BaseHeroEvent(Event):
    name: str
    power: str


class HeroAEvent(BaseHeroEvent):
    pass


class HeroBEvent(BaseHeroEvent):
    pass


class HeroCEvent(BaseHeroEvent):
    pass


class HeroDEvent(BaseHeroEvent):
    pass


class HeroEEvent(BaseHeroEvent):
    pass


class HeroFEvent(BaseHeroEvent):
    pass


@sub(
    HeroAEvent,
    HeroBEvent,
    HeroCEvent,
    HeroDEvent,
    HeroEEvent,
    HeroFEvent,
    bus=bus,
)
async def sub_handler(
    e: (
        HeroAEvent
        | HeroBEvent
        | HeroCEvent
        | HeroDEvent
        | HeroEEvent
        | HeroFEvent
    ),
) -> None:
    print("HeroEvent type:", type(e))
    return None


async def main():
    completed = []
    async with bus(
        HeroAEvent(name="Spider-Man", power="spider"),
        HeroBEvent(name="Batman", power="money"),
        HeroCEvent(name="SuperMan", power="sun"),
        HeroDEvent(name="Spider-Man", power="spider"),
        HeroEEvent(name="Batman", power="money"),
        HeroFEvent(name="SuperMan", power="sun"),
    ) as event_group_in_bus:
        async for event_state in event_group_in_bus.as_completed():
            event_result: EventResult[
                HeroAEvent
                | HeroBEvent
                | HeroCEvent
                | HeroDEvent
                | HeroEEvent
                | HeroFEvent
            ] = await event_state.wait()
            completed.append(type(event_result.state.event).__name__)
    print("Event Results:", sorted(completed))


asyncio.run(main())
