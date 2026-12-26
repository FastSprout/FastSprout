import asyncio
from collections.abc import AsyncIterator

import pytest

from fastsprout.interfaces.events import EventResult, EventState
from fastsprout.testing.core import given, then, when

from .common import MessageEvent, ReplySchema


class TestResultRouting:
    @given("an event with pending reply and unrelated subscriber results")
    def state(self) -> EventState[MessageEvent]:
        return EventState(MessageEvent(value=1))

    @given("a reply view created before or after subscriber completion")
    def early_view(self, request: pytest.FixtureRequest) -> bool:
        return request.param

    @when("subscribers return a reply, a mixed sequence and unrelated data")
    async def routed(
        self, state: EventState[MessageEvent], early_view: bool
    ) -> EventResult[MessageEvent, ReplySchema]:
        if early_view:
            state.result.route(ReplySchema)
        for value in (
            ReplySchema(value=2),
            [ReplySchema(value=3), "other"],
            "other",
            None,
        ):
            future: asyncio.Future[
                ReplySchema | list[ReplySchema | str] | str | None
            ] = asyncio.get_running_loop().create_future()
            state.result.add_pending(future)
            future.set_result(value)
        await state.wait()
        return await state.wait(ReplySchema)

    @pytest.mark.parametrize("early_view", [True, False], indirect=True)
    @then("the view selects replies without changing the raw results")
    def test_selects_schema(
        self,
        state: EventState[MessageEvent],
        routed: EventResult[MessageEvent, ReplySchema],
    ) -> None:
        done, pending = routed
        raw, _ = state.result
        assert done == [ReplySchema(value=2), ReplySchema(value=3)]
        assert raw == [
            ReplySchema(value=2),
            [ReplySchema(value=3), "other"],
            "other",
        ]
        assert routed is state.result.route(ReplySchema)
        assert routed.route(ReplySchema) is routed
        assert routed.state is state
        assert pending == []
        assert routed.errors == ()
        assert routed == routed
        assert routed != state.result
        assert len({routed, state.result}) == 2
        done.clear()
        retained, _ = routed
        assert retained == [ReplySchema(value=2), ReplySchema(value=3)]

    @when("an unrelated result finishes while a reply remains pending")
    async def timed_out(
        self, state: EventState[MessageEvent]
    ) -> tuple[
        EventResult[MessageEvent, ReplySchema], asyncio.Future[ReplySchema]
    ]:
        unrelated: asyncio.Future[str] = (
            asyncio.get_running_loop().create_future()
        )
        reply: asyncio.Future[ReplySchema] = (
            asyncio.get_running_loop().create_future()
        )
        state.result.add_pending(unrelated)
        state.result.add_pending(reply)
        unrelated.set_result("unrelated")
        result = await state.wait(
            ReplySchema, return_when="FIRST_COMPLETED", timeout=0
        )
        return result, reply

    @then(
        "a schema timeout retains the pending future and returns no unrelated value"
    )
    def test_timeout(
        self,
        timed_out: tuple[
            EventResult[MessageEvent, ReplySchema], asyncio.Future[ReplySchema]
        ],
    ) -> None:
        result, reply = timed_out
        done, pending = result
        assert done == []
        assert pending == [reply]
        assert not reply.cancelled()

    @when("the reply arrives after the first schema wait timed out")
    async def resumed(
        self,
        state: EventState[MessageEvent],
        timed_out: tuple[
            EventResult[MessageEvent, ReplySchema], asyncio.Future[ReplySchema]
        ],
    ) -> EventResult[MessageEvent, ReplySchema]:
        _, reply = timed_out
        reply.set_result(ReplySchema(value=4))
        return await state.wait(ReplySchema, return_when="FIRST_COMPLETED")

    @then("the same view receives the late reply")
    def test_resume(
        self, resumed: EventResult[MessageEvent, ReplySchema]
    ) -> None:
        done, pending = resumed
        assert done == [ReplySchema(value=4)]
        assert pending == []

    @when("a subscriber fails before or after the view is created")
    async def failed(
        self, state: EventState[MessageEvent], early_view: bool
    ) -> EventResult[MessageEvent, ReplySchema]:
        future: asyncio.Future[ReplySchema] = (
            asyncio.get_running_loop().create_future()
        )
        state.result.add_pending(future)
        if early_view:
            state.result.route(ReplySchema)
        future.set_exception(ValueError("subscriber failed"))
        await state.wait()
        return await state.wait(ReplySchema, return_when="FIRST_EXCEPTION")

    @pytest.mark.parametrize("early_view", [True, False], indirect=True)
    @then("schema routing retains subscriber errors")
    def test_errors(
        self, failed: EventResult[MessageEvent, ReplySchema]
    ) -> None:
        done, pending = failed
        assert done == []
        assert pending == []
        assert len(failed.errors) == 1
        assert isinstance(failed.errors[0], ValueError)

    @when("an unrelated handler finishes before a delayed matching reply")
    async def first_reply(
        self, state: EventState[MessageEvent]
    ) -> EventResult[MessageEvent, ReplySchema]:
        unrelated: asyncio.Future[str] = (
            asyncio.get_running_loop().create_future()
        )
        reply: asyncio.Future[ReplySchema] = (
            asyncio.get_running_loop().create_future()
        )
        state.result.add_pending(unrelated)
        state.result.add_pending(reply)
        unrelated.set_result("ignored")
        asyncio.get_running_loop().call_later(
            0.01, reply.set_result, ReplySchema(value=5)
        )
        return await state.wait(ReplySchema, return_when="FIRST_COMPLETED")

    @then("FIRST_COMPLETED waits for the requested schema")
    def test_first_reply(
        self, first_reply: EventResult[MessageEvent, ReplySchema]
    ) -> None:
        done, pending = first_reply
        assert done == [ReplySchema(value=5)]
        assert pending == []

    @when("two callers await a reply while another handler remains pending")
    async def concurrent_waits(
        self, state: EventState[MessageEvent]
    ) -> AsyncIterator[list[EventResult[MessageEvent, ReplySchema]]]:
        first: asyncio.Future[ReplySchema] = (
            asyncio.get_running_loop().create_future()
        )
        second: asyncio.Future[ReplySchema] = (
            asyncio.get_running_loop().create_future()
        )
        state.result.add_pending(first)
        state.result.add_pending(second)
        waiters = [
            asyncio.create_task(
                state.wait(ReplySchema, return_when="FIRST_COMPLETED")
            )
            for _ in range(2)
        ]
        asyncio.get_running_loop().call_later(
            0.01, first.set_result, ReplySchema(value=6)
        )
        try:
            yield await asyncio.wait_for(asyncio.gather(*waiters), timeout=1)
        finally:
            second.cancel()
            for waiter in waiters:
                waiter.cancel()
            await asyncio.gather(*waiters, return_exceptions=True)

    @then("both callers receive the first matching reply")
    def test_concurrent_waits(
        self, concurrent_waits: list[EventResult[MessageEvent, ReplySchema]]
    ) -> None:
        assert len(concurrent_waits) == 2
        assert concurrent_waits[0] is concurrent_waits[1]
        done, pending = concurrent_waits[0]
        assert done == [ReplySchema(value=6)]
        assert len(pending) == 1
