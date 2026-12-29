from asyncio import Event as Signal
from asyncio import timeout
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager

from fastsprout.core import dataclass
from fastsprout.interfaces.events import (
    FIRST_COMPLETED,
    EventBus,
    EventResult,
    EventState,
    sub,
)
from fastsprout.interfaces.events.backend.in_memory import InMemoryBroker
from fastsprout.testing.core import given, then, when

from ..event.common import MessageEvent, ReplySchema


@dataclass
class Completion:
    state: EventState[MessageEvent]
    release: Signal
    values: tuple[int, ...]
    pending_count: int


class BaseTestBroker:
    def make_broker(self) -> AbstractAsyncContextManager[InMemoryBroker]:
        raise NotImplementedError

    @given("a real broker with automatic cleanup")
    async def broker(self) -> AsyncIterator[InMemoryBroker]:
        async with self.make_broker() as broker:
            yield broker

    @given("an EventBus using the broker adapter")
    def bus(self, broker: InMemoryBroker) -> EventBus:
        return EventBus(broker)

    @when("a message is published and all handlers finish")
    async def delivered(self, bus: EventBus) -> EventState[MessageEvent]:
        @sub(MessageEvent, bus=bus)
        async def handler(event: MessageEvent) -> ReplySchema:
            return ReplySchema(value=event.value + 1)

        async with timeout(15):
            state = await bus.publish(MessageEvent(value=1))
            await state.wait()
        return state

    @then("delivery preserves event identity and subscriber results")
    async def test_delivery(
        self, bus: EventBus, delivered: EventState[MessageEvent]
    ) -> None:
        done, pending = delivered.result
        assert len(done) == 1
        assert isinstance(done[0], ReplySchema)
        assert done[0].value == 2
        assert pending == []
        assert await bus.get(delivered.event) is delivered
        assert not await bus.retract(delivered)

    @when("the published event is awaited using its reply schema")
    async def routed(
        self, delivered: EventState[MessageEvent]
    ) -> EventResult[MessageEvent, ReplySchema]:
        return await delivered.wait(ReplySchema)

    @then("schema routing works through the broker's shared event state")
    def test_result_schema(
        self, routed: EventResult[MessageEvent, ReplySchema]
    ) -> None:
        done, pending = routed
        assert [reply.value for reply in done] == [2]
        assert pending == []
        assert routed.errors == ()

    @when("only the fast handler finishes")
    async def first_completion(
        self, bus: EventBus
    ) -> AsyncIterator[Completion]:
        release = Signal()

        @sub(MessageEvent, bus=bus)
        async def fast(event: MessageEvent) -> ReplySchema:
            return ReplySchema(value=event.value)

        @sub(MessageEvent, bus=bus)
        async def slow(event: MessageEvent) -> ReplySchema:
            await release.wait()
            return ReplySchema(value=event.value + 1)

        async with timeout(15):
            state = await bus.publish(MessageEvent(value=1))
            done, pending = await state.wait(
                ReplySchema, return_when=FIRST_COMPLETED
            )
        try:
            yield Completion(
                state,
                release,
                tuple(reply.value for reply in done),
                len(pending),
            )
        finally:
            release.set()
            async with timeout(15):
                await state.wait()

    @then("FIRST_COMPLETED leaves slow subscribers running")
    def test_wait(self, first_completion: Completion) -> None:
        assert first_completion.values == (1,)
        assert first_completion.pending_count == 1

    @when("the remaining subscriber is released")
    async def completed(
        self, first_completion: Completion
    ) -> EventResult[MessageEvent, ReplySchema]:
        first_completion.release.set()
        async with timeout(15):
            return await first_completion.state.wait(ReplySchema)

    @then("all subscriber results remain available after completion")
    def test_all_completed(
        self, completed: EventResult[MessageEvent, ReplySchema]
    ) -> None:
        done, pending = completed
        assert sorted(reply.value for reply in done) == [1, 2]
        assert pending == []

    @when("a handler rejects the published message")
    async def rejected(
        self, bus: EventBus
    ) -> EventResult[MessageEvent, ReplySchema]:
        @sub(MessageEvent, bus=bus)
        async def handler(event: MessageEvent) -> None:
            raise RuntimeError(f"rejected {event.value}")

        async with timeout(15):
            state = await bus.publish(MessageEvent(value=3))
            return await state.wait(ReplySchema)

    @then("subscriber failures remain available on the event result")
    def test_handler_failure(
        self, rejected: EventResult[MessageEvent, ReplySchema]
    ) -> None:
        assert any(isinstance(error, RuntimeError) for error in rejected.errors)
        done, pending = rejected
        assert done == []
        assert pending == []

    @when("a handler is added between two publications")
    async def late_delivery(
        self, bus: EventBus
    ) -> EventResult[MessageEvent, ReplySchema]:
        async with timeout(15):
            first = await bus.publish(MessageEvent(value=1))
            await first.wait()

            @sub(MessageEvent, bus=bus)
            async def handler(event: MessageEvent) -> ReplySchema:
                return ReplySchema(value=event.value)

            second = await bus.publish(MessageEvent(value=2))
            return await second.wait(ReplySchema)

    @then("late subscriptions start on the next dispatch")
    def test_late_subscription(
        self, late_delivery: EventResult[MessageEvent, ReplySchema]
    ) -> None:
        done, pending = late_delivery
        assert [reply.value for reply in done] == [2]
        assert pending == []
