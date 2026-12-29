"""Publish an event and wait for its subscribed handler."""

import asyncio

from fastsprout.interfaces.events import Event, EventBus, pub, sub

bus = EventBus()


class UserCreatedEvent(Event):
    email: str


@sub(UserCreatedEvent, bus=bus)
async def send_welcome(event: UserCreatedEvent) -> None:
    print(f"Welcome sent to {event.email}")


@pub(bus=bus)
async def register_user() -> UserCreatedEvent:
    return UserCreatedEvent(email="ada@example.com")


async def main() -> None:
    event = await register_user()
    state = await bus.get(event)
    if state is None:
        raise RuntimeError("The event was not published")
    await state.wait()


if __name__ == "__main__":
    asyncio.run(main())
