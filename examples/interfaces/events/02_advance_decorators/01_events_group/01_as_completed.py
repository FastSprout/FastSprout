"""Handle several event types and consume states as they complete."""

import asyncio

from fastsprout.interfaces.events import (
    Event,
    EventBus,
    EventResult,
    EventStatesGroup,
    sub,
)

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


async def run_example_as_completed():
    event_states_group: EventStatesGroup[
        HeroAEvent, HeroBEvent, HeroCEvent, HeroDEvent, HeroEEvent, HeroFEvent
    ] = await bus.publish(
        HeroAEvent(name="Spider-Man", power="spider"),
        HeroBEvent(name="Batman", power="money"),
        HeroCEvent(name="SuperMan", power="sun"),
        HeroDEvent(name="Spider-Man", power="spider"),
        HeroEEvent(name="Batman", power="money"),
        HeroFEvent(name="SuperMan", power="sun"),
    )
    completed = []
    async for event_state in bus.as_completed(event_states_group):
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


async def main():
    await run_example_as_completed()


asyncio.run(main())
