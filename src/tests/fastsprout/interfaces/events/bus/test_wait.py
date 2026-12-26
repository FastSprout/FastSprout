import asyncio
from collections.abc import AsyncIterator

from fastsprout.interfaces.events import EventBus, EventResult, EventState
from fastsprout.interfaces.events.backend.in_memory import InMemoryBroker
from fastsprout.interfaces.events.event import Eventable
from fastsprout.testing.core import given, then, when

from ..backend.base_test_broker import Completion, MessageEvent


class FutureBroker(InMemoryBroker):
    async def dispatch[E: Eventable](self, event_state: EventState[E]) -> None:
        future: asyncio.Future[MessageEvent] = (
            asyncio.get_running_loop().create_future()
        )
        event_state.result.add_pending(future)
        future.set_result(MessageEvent(value=3))


class TestWait:
    @given("two subscribers returning different results")
    def responding_bus(self, bus: EventBus) -> EventBus:
        async def first(event: MessageEvent) -> MessageEvent:
            return MessageEvent(value=event.value + 1)

        async def second(event: MessageEvent) -> MessageEvent:
            return MessageEvent(value=event.value + 2)

        bus.subscribe(MessageEvent, first)
        bus.subscribe(MessageEvent, second)
        return bus

    @when("all subscribers finish")
    async def completed(
        self, responding_bus: EventBus
    ) -> EventResult[MessageEvent, MessageEvent]:
        state = await responding_bus.publish(MessageEvent(value=1))
        return await state.wait(MessageEvent)

    @then("wait collects both subscriber results without errors")
    def test_multiple_subscribers(
        self, completed: EventResult[MessageEvent, MessageEvent]
    ) -> None:
        successful, pending = completed
        assert {event.value for event in successful} == {2, 3}
        assert pending == []
        assert completed.errors == ()

    @when("a subscriber fails")
    async def failed(
        self, bus: EventBus
    ) -> EventResult[MessageEvent, MessageEvent]:
        async def handler(event: MessageEvent) -> None:
            raise ValueError(event.value)

        bus.subscribe(MessageEvent, handler)
        state = await bus.publish(MessageEvent(value=1))
        return await state.wait(MessageEvent, return_when="FIRST_EXCEPTION")

    @then("FIRST_EXCEPTION retains the handler error")
    def test_handler_errors(
        self, failed: EventResult[MessageEvent, MessageEvent]
    ) -> None:
        successful, pending = failed
        assert successful == []
        assert pending == []
        assert len(failed.errors) == 1
        assert isinstance(failed.errors[0], ValueError)

    @when("the fast subscriber finishes before the blocked subscriber")
    async def first_completion(
        self, bus: EventBus
    ) -> AsyncIterator[Completion]:
        release = asyncio.Event()

        async def slow(event: MessageEvent) -> MessageEvent:
            await release.wait()
            return MessageEvent(value=event.value + 1)

        async def fast(event: MessageEvent) -> MessageEvent:
            return MessageEvent(value=event.value + 2)

        bus.subscribe(MessageEvent, slow)
        bus.subscribe(MessageEvent, fast)
        state = await bus.publish(MessageEvent(value=1))
        successful, pending = await state.wait(
            MessageEvent, return_when="FIRST_COMPLETED"
        )
        try:
            yield Completion(
                state,
                release,
                tuple(event.value for event in successful),
                len(pending),
            )
        finally:
            release.set()
            await state.wait()

    @then("FIRST_COMPLETED keeps the remaining subscriber pending")
    def test_first_completed(self, first_completion: Completion) -> None:
        assert first_completion.values == (3,)
        assert first_completion.pending_count == 1

    @when("the pending subscriber is released")
    async def remaining_completion(
        self, first_completion: Completion
    ) -> EventResult[MessageEvent, MessageEvent]:
        first_completion.release.set()
        return await first_completion.state.wait(MessageEvent)

    @then("a subsequent wait retains all results")
    def test_remaining_completion(
        self, remaining_completion: EventResult[MessageEvent, MessageEvent]
    ) -> None:
        successful, pending = remaining_completion
        assert {event.value for event in successful} == {2, 3}
        assert pending == []


class TestMultipleBrokers:
    @given("a second broker supplying a future result")
    async def multi_bus(
        self, broker: InMemoryBroker
    ) -> AsyncIterator[EventBus]:
        future_broker = FutureBroker()
        try:
            bus = EventBus(broker, future_broker)

            async def handler(event: MessageEvent) -> MessageEvent:
                return MessageEvent(value=event.value + 1)

            bus.subscribe(MessageEvent, handler)
            yield bus
        finally:
            await future_broker.stop()

    @when("both brokers complete their work")
    async def completed(
        self, multi_bus: EventBus
    ) -> EventResult[MessageEvent, MessageEvent]:
        state = await multi_bus.publish(MessageEvent(value=1))
        return await state.wait(MessageEvent)

    @then("wait includes results registered by either broker")
    def test_other_broker_results(
        self, completed: EventResult[MessageEvent, MessageEvent]
    ) -> None:
        successful, pending = completed
        assert {event.value for event in successful} == {2, 3}
        assert pending == []
