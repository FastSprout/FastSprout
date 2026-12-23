import subprocess
import sys
from collections.abc import AsyncGenerator
from contextlib import aclosing
from typing import Self

import pytest

from fastsprout.core.types.iterable import resolve_any_iterable, stream_source
from fastsprout.testing.core import given, then, when


class TestUntypedIterable:
    @given("a scalar passed to iterable resolution by an untyped caller")
    def client(self) -> str:
        return """
import asyncio
from fastsprout.core.types.iterable import resolve_any_iterable

asyncio.run(anext(resolve_any_iterable(1)))
"""

    @when("iteration starts")
    def rejected(self, client: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-c", client],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )

    @then("the scalar is rejected with an explicit iterable contract error")
    def test_scalar(self, rejected: subprocess.CompletedProcess[str]) -> None:
        assert rejected.returncode != 0
        assert (
            "TypeError: Expected an iterable or async iterable"
            in rejected.stderr
        )


async def test_async_generator_can_recover_from_consumer_error() -> None:
    # given
    failure = ValueError("consumer failure")
    received: list[ValueError] = []

    async def source() -> AsyncGenerator[int, None]:
        try:
            yield 1
        except ValueError as error:
            received.append(error)
            yield 2

    # when
    async with aclosing(resolve_any_iterable(source())) as items:
        first = await anext(items)
        recovered = await items.athrow(failure)

    # then
    assert (first, recovered) == (1, 2)
    assert received == [failure]


async def test_exhausted_source_does_not_replace_the_consumer_error() -> None:
    async def values() -> AsyncGenerator[int, None]:
        try:
            yield 1
        except ValueError:
            return

    failure = ValueError("consumer failed")
    with pytest.raises(ValueError) as caught:
        async with stream_source(values()) as stream:
            assert await anext(stream) == 1
            raise failure

    assert caught.value is failure


async def test_plain_async_iterator_propagates_consumer_error() -> None:
    class Values:
        def __aiter__(self) -> Self:
            return self

        async def __anext__(self) -> int:
            return 1

    failure = ValueError("consumer failed")
    async with aclosing(resolve_any_iterable(Values())) as stream:
        assert await anext(stream) == 1
        with pytest.raises(ValueError) as caught:
            await stream.athrow(failure)

    assert caught.value is failure


async def test_plain_sync_iterator_propagates_consumer_error() -> None:
    # given
    failure = ValueError("consumer failed")

    # when
    async with aclosing(resolve_any_iterable(iter([1]))) as stream:
        assert await anext(stream) == 1
        with pytest.raises(ValueError) as caught:
            await stream.athrow(failure)

    # then
    assert caught.value is failure
