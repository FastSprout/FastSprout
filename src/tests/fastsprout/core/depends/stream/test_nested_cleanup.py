"""Close active child streams when their parent finishes."""

import asyncio
from collections.abc import AsyncGenerator

import pytest

from fastsprout.core import FastSproutError
from fastsprout.core.depends.invocation import stream_dependencies
from fastsprout.core.depends.stream.retention import active_scope


@pytest.mark.parametrize(
    "error_type", [FastSproutError, asyncio.CancelledError]
)
async def test_children_receive_parent_error_in_reverse_order(
    error_type: type[BaseException],
) -> None:
    events: list[str] = []
    errors: list[BaseException] = []

    @stream_dependencies
    async def child(name: str) -> AsyncGenerator[str, None]:
        events.append(f"open:{name}")
        try:
            yield name
        except BaseException as error:
            errors.append(error)
            raise
        finally:
            events.append(f"close:{name}")

    @stream_dependencies
    async def parent() -> AsyncGenerator[None, None]:
        first = child("first")
        second = child("second")
        await anext(first)
        await anext(second)
        yield

    stream = parent()
    await anext(stream)
    failure = error_type("stopped")
    with pytest.raises(error_type) as caught:
        await stream.athrow(failure)

    assert caught.value is failure
    assert errors == [failure, failure]
    assert events == [
        "open:first",
        "open:second",
        "close:second",
        "close:first",
    ]


async def test_finished_children_leave_no_entries_in_long_lived_parent() -> (
    None
):
    @stream_dependencies
    async def child() -> AsyncGenerator[int, None]:
        yield 1

    @stream_dependencies
    async def parent() -> AsyncGenerator[int, None]:
        for _ in range(50):
            values = [value async for value in child()]
            scope = active_scope()
            assert scope is not None and scope.children == {}
            yield sum(values)

    assert [value async for value in parent()] == [1] * 50


async def test_other_children_close_when_one_cleanup_fails() -> None:
    events: list[str] = []

    @stream_dependencies
    async def child(name: str) -> AsyncGenerator[None, None]:
        try:
            yield
        finally:
            events.append(name)
            if name == "second":
                raise FastSproutError("cleanup failed")

    @stream_dependencies
    async def parent() -> AsyncGenerator[None, None]:
        first = child("first")
        second = child("second")
        await anext(first)
        await anext(second)
        yield

    stream = parent()
    await anext(stream)
    with pytest.raises(FastSproutError, match="cleanup failed"):
        await stream.aclose()
    assert events == ["second", "first"]


async def test_child_suppression_does_not_hide_parent_failure() -> None:
    events: list[str] = []

    @stream_dependencies
    async def child() -> AsyncGenerator[None, None]:
        try:
            yield
        except FastSproutError:
            events.append("child handled failure")

    @stream_dependencies
    async def parent() -> AsyncGenerator[None, None]:
        stream = child()
        await anext(stream)
        yield

    stream = parent()
    await anext(stream)
    with pytest.raises(FastSproutError, match="parent failed"):
        await stream.athrow(FastSproutError("parent failed"))
    assert events == ["child handled failure"]


async def test_cancelling_waiting_child_closes_parent() -> None:
    events: list[str] = []
    started = asyncio.Event()
    pending = asyncio.Event()

    @stream_dependencies
    async def child() -> AsyncGenerator[int, None]:
        try:
            yield 1
            started.set()
            await pending.wait()
        finally:
            events.append("child")

    @stream_dependencies
    async def parent() -> AsyncGenerator[int, None]:
        try:
            async for value in child():
                yield value
        finally:
            events.append("parent")

    async def consume() -> list[int]:
        return [value async for value in parent()]

    task = asyncio.create_task(consume())
    await asyncio.wait_for(started.wait(), timeout=1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert events == ["child", "parent"]
