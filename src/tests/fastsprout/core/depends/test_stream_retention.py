"""Keep nested stream dependencies open only for deferred work."""

from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import AsyncExitStack
from functools import partial

import pytest

from fastsprout.core import Depends
from fastsprout.core.depends.invocation import stream_dependencies
from fastsprout.core.depends.stream_worker import (
    RetentionScope,
    defer_stream_exit,
)


async def resource(events: list[str]) -> AsyncIterator[int]:
    events.append("open")
    try:
        yield 7
    finally:
        events.append("close")


def nested_stream(
    events: list[str], work: list[str], inner_deferred: bool
) -> AsyncGenerator[int, None]:
    @stream_dependencies
    async def inner(
        value: int = Depends(partial(resource, events)),
    ) -> AsyncGenerator[int, None]:
        if inner_deferred:
            work.append("inner")
        yield value

    @stream_dependencies
    async def outer() -> AsyncGenerator[int, None]:
        async for value in inner():
            yield value
        work.append("outer")

    return outer()


@pytest.mark.parametrize(
    ("inner_deferred", "expected_work", "expected_before_response"),
    [
        (False, ["outer"], ["open", "close"]),
        (True, ["inner", "outer"], ["open"]),
    ],
)
async def test_nested_stream_resources_follow_deferred_work(
    inner_deferred: bool,
    expected_work: list[str],
    expected_before_response: list[str],
) -> None:
    # given
    events: list[str] = []
    work: list[str] = []

    # when
    async with AsyncExitStack() as response:

        def begin() -> Callable[[], AsyncExitStack | None]:
            count = len(work)
            return lambda: response if len(work) > count else None

        token = defer_stream_exit.set(RetentionScope(begin))
        response.callback(defer_stream_exit.reset, token)
        result = [
            value async for value in nested_stream(events, work, inner_deferred)
        ]
        before_response = list(events)

    # then
    assert result == [7]
    assert work == expected_work
    assert before_response == expected_before_response
    assert events == ["open", "close"]
