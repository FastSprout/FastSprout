"""Preserve generator behavior behind a dependency-managed async iterable."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterable, Generator
from contextlib import aclosing
from typing import Self, cast

import pytest

from fastsprout.core import Depends
from fastsprout.core.depends.invocation import (
    is_dependency_stream,
    is_sync_action,
    stream_dependencies,
    sync_dependencies,
    sync_generator_dependencies,
)
from fastsprout.core.depends.stream.action import StaticStreamAction


def test_stream_detection_does_not_read_an_unrelated_object() -> None:
    # given
    class Value:
        @property
        def __func__(self) -> None:
            pytest.fail("unrelated property was accessed")

    # when
    result = is_dependency_stream(Value())

    # then
    assert not result


def test_stream_detection_does_not_read_an_unrelated_callable() -> None:
    class Value:
        @property
        def __func__(self) -> None:
            pytest.fail("unrelated property was accessed")

        def __call__(self) -> None:
            pass

    assert not is_dependency_stream(Value())


async def test_stream_detection_recognizes_bound_methods() -> None:
    class Values:
        @stream_dependencies
        async def values(self) -> AsyncGenerator[int, None]:
            yield 1

    assert is_dependency_stream(Values.values)
    assert is_dependency_stream(Values().values)


class StreamResources:
    def __init__(self) -> None:
        self.events: list[str] = []

    def resource(self) -> Generator[int, None, None]:
        self.events.append("open")
        try:
            yield 7
        finally:
            self.events.append("close")


def test_sync_action_marker_distinguishes_wrapped_callables() -> None:
    # given
    def plain() -> int:
        return 7

    # when
    wrapped = sync_dependencies(plain)

    # then
    assert is_sync_action(wrapped)
    assert not is_sync_action(plain)
    assert not is_sync_action(object())


async def test_reused_static_stream_keeps_its_original_owner() -> None:
    # given
    async def values() -> AsyncGenerator[int, None]:
        yield 7

    class First:
        stream = StaticStreamAction(values)

    bound = First().stream

    class Second:
        stream = StaticStreamAction(bound)

    # when
    reused = Second().stream
    result = [value async for value in reused()]

    # then
    assert reused is bound
    assert result == [7]


async def test_sent_value_reaches_managed_async_generator() -> None:
    # given
    resources = StreamResources()

    @stream_dependencies
    async def values(
        value: int = Depends(resources.resource),
    ) -> AsyncGenerator[str, str]:
        sent = yield str(value)
        yield sent

    # when
    async with aclosing(cast(AsyncGenerator[str, str], values())) as stream:
        first = await anext(stream)
        second = await stream.asend("sent")
        assert resources.events == ["open"]

    # then
    assert (first, second) == ("7", "sent")
    assert resources.events == ["open", "close"]


async def test_sent_value_after_error_reaches_generator() -> None:
    @stream_dependencies
    async def values() -> AsyncGenerator[str, str]:
        try:
            yield "ready"
        except ValueError:
            sent = yield "retry"
            yield sent

    async with aclosing(cast(AsyncGenerator[str, str], values())) as stream:
        assert await anext(stream) == "ready"
        assert await stream.athrow(ValueError("retry")) == "retry"
        assert await stream.asend("sent") == "sent"


def test_consumer_error_reaches_synchronous_generator() -> None:
    # given
    events: list[str] = []
    failure = ValueError("try again")

    @sync_generator_dependencies
    def values() -> Generator[int, None, None]:
        try:
            yield 7
        except ValueError as error:
            assert error is failure
            yield 8
        finally:
            events.append("closed")

    # when
    stream = values()
    first = next(stream)
    second = stream.throw(failure)
    stream.close()

    # then
    assert (first, second) == (7, 8)
    assert events == ["closed"]


@pytest.mark.parametrize(
    "failure",
    [
        ValueError("try again"),
        asyncio.CancelledError("try again"),
        BaseExceptionGroup(
            "try again", [ValueError("failed"), asyncio.CancelledError()]
        ),
    ],
)
async def test_consumer_error_reaches_wrapped_generator(
    failure: BaseException,
) -> None:
    # given
    resources = StreamResources()

    @stream_dependencies
    def read(value: int = Depends(resources.resource)) -> AsyncIterable[int]:
        async def values() -> AsyncGenerator[int, None]:
            try:
                yield value
            except type(failure) as error:
                assert error is failure
                yield value + 1

        class Rows:
            def __aiter__(self) -> AsyncGenerator[int, None]:
                resources.events.append("iterate")
                return values()

        return Rows()

    # when
    async with aclosing(read()) as stream:
        first = await anext(stream)
        second = await stream.athrow(failure)
        assert resources.events == ["open", "iterate"]

    # then
    assert (first, second) == (7, 8)
    assert resources.events == ["open", "iterate", "close"]


@pytest.mark.parametrize("closeable", [False, True])
async def test_consumer_error_closes_an_iterator_without_athrow(
    closeable: bool,
) -> None:
    events: list[str] = []

    class Rows:
        def __aiter__(self) -> Self:
            events.append("iterate")
            return self

        async def __anext__(self) -> int:
            return 7

    class CloseableRows(Rows):
        async def aclose(self) -> None:
            events.append("close")

    @stream_dependencies
    def read() -> AsyncIterable[int]:
        return CloseableRows() if closeable else Rows()

    failure = ValueError("stop")
    async with aclosing(read()) as stream:
        assert await anext(stream) == 7
        assert await anext(stream) == 7
        with pytest.raises(ValueError) as caught:
            await stream.athrow(failure)

    assert caught.value is failure
    assert events == (["iterate", "close"] if closeable else ["iterate"])
