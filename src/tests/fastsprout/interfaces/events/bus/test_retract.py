import asyncio

from fastsprout.interfaces.events import EventBus, EventState
from fastsprout.testing.core import given, then, when

from ..backend.base_test_broker import MessageEvent


class TestRetraction:
    @given("a recorder of handled messages")
    def seen(self) -> list[MessageEvent]:
        return []

    @when("a published message is retracted before its handler starts")
    async def pending_retraction(
        self, bus: EventBus, seen: list[MessageEvent]
    ) -> tuple[bool, EventState[MessageEvent] | None]:
        async def handler(event: MessageEvent) -> None:
            seen.append(event)

        bus.subscribe(MessageEvent, handler)
        event = MessageEvent(value=1)
        state = await bus.publish(event)
        retracted = await bus.retract(state)
        await asyncio.sleep(0)
        return retracted, await bus.get(event)

    @then("retraction prevents dispatch and removes the stored state")
    def test_pending_handler(
        self,
        pending_retraction: tuple[bool, EventState[MessageEvent] | None],
        seen: list[MessageEvent],
    ) -> None:
        retracted, state = pending_retraction
        assert retracted
        assert state is None
        assert seen == []

    @when("retraction is attempted after a handler starts")
    async def running_retraction(self, bus: EventBus) -> bool:
        started = asyncio.Event()
        release = asyncio.Event()

        async def handler(event: MessageEvent) -> None:
            started.set()
            await release.wait()

        bus.subscribe(MessageEvent, handler)
        state = await bus.publish(MessageEvent(value=1))
        try:
            await asyncio.wait_for(started.wait(), timeout=1)
            return await bus.retract(state)
        finally:
            release.set()
            await state.wait()

    @then("a running handler cannot be retracted")
    def test_running_handler(self, running_retraction: bool) -> None:
        assert not running_retraction

    @given("a state that was never registered by the bus")
    def unknown_state(self) -> EventState[MessageEvent]:
        return EventState(MessageEvent(value=99))

    @when("an unknown state is retracted")
    async def unknown_retraction(
        self, bus: EventBus, unknown_state: EventState[MessageEvent]
    ) -> bool:
        return await bus.retract(unknown_state)

    @then("retracting an unknown state returns false")
    def test_unknown_state(self, unknown_retraction: bool) -> None:
        assert not unknown_retraction
