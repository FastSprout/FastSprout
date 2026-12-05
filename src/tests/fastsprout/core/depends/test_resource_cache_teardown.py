"""A closed resource is no longer available from the cache."""

import asyncio
from collections.abc import AsyncIterator, Callable, Generator

import pytest

from fastsprout.actions import action
from fastsprout.core import Depends


def tracked_resource(
    calls: list[tuple[str, int]], *, asynchronous: bool
) -> Callable[[], Generator[int, None, None] | AsyncIterator[int]]:
    def resource() -> Generator[int, None, None]:
        number = len(calls) + 1
        calls.append(("open", number))
        try:
            yield number
        finally:
            calls.append(("close", number))

    async def async_resource() -> AsyncIterator[int]:
        iterator = resource()
        try:
            yield next(iterator)
        finally:
            iterator.close()

    return async_resource if asynchronous else resource


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_resource_is_not_reused_while_another_resource_is_closing(
    asynchronous: bool,
) -> None:
    # given
    closing, child_done = asyncio.Event(), asyncio.Event()
    calls: list[tuple[str, int]] = []
    pending: list[asyncio.Task[int]] = []

    async def blocker() -> AsyncIterator[None]:
        yield
        closing.set()
        await child_done.wait()

    selected = tracked_resource(calls, asynchronous=asynchronous)

    async def wait() -> None:
        await closing.wait()

    @action
    async def child(
        start: None = Depends(wait), value: int = Depends(selected)
    ) -> int:
        child_done.set()
        return value

    @action
    async def parent(
        keep: None = Depends(blocker), value: int = Depends(selected)
    ) -> None:
        assert value == 1
        pending.append(asyncio.create_task(child()))

    # when
    await asyncio.wait_for(parent(), timeout=2)

    # then
    assert await pending[0] == 3
    assert calls == [("open", 1), ("close", 1), ("open", 3), ("close", 3)]


async def test_resource_is_available_to_its_own_cleanup_action() -> None:
    # given
    calls: list[str] = []

    async def resource() -> AsyncIterator[int]:
        calls.append("open")
        assert calls == ["open"]
        yield 1
        await audit()
        calls.append("close")

    @action
    async def audit(value: int = Depends(resource)) -> None:
        assert value == 1
        calls.append("audit")

    @action
    async def run(value: int = Depends(resource)) -> int:
        return value

    # when
    result = await run()

    # then
    assert result == 1
    assert calls == ["open", "audit", "close"]
