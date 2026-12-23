"""Do not open a dependency after its enclosing scope exits."""

import asyncio
import sys
from collections.abc import AsyncGenerator, AsyncIterator, Iterator

import pytest

from fastsprout.actions import action
from fastsprout.core import Depends, FastSproutError
from fastsprout.core.depends.scope import async_invocation_scope


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_paused_dependency_cannot_open_resource_after_invocation_closes(
    asynchronous: bool,
) -> None:
    # given
    opening, resume = asyncio.Event(), asyncio.Event()
    calls: list[str] = []

    async def wait() -> None:
        opening.set()
        await resume.wait()

    def resource(start: None = Depends(wait)) -> Iterator[int]:
        calls.append("open")
        yield 1

    async def async_resource(start: None = Depends(wait)) -> AsyncIterator[int]:
        calls.append("open")
        yield 1

    selected = async_resource if asynchronous else resource

    @action
    async def child(value: int = Depends(selected)) -> int:
        return value

    # when
    async with async_invocation_scope():
        pending = asyncio.create_task(child())
        await asyncio.wait_for(opening.wait(), timeout=2)
    resume.set()
    with pytest.raises(FastSproutError, match="invocation has closed"):
        await asyncio.wait_for(pending, timeout=2)

    # then
    assert calls == []


async def test_paused_child_does_not_receive_a_closed_cached_resource() -> None:
    # given
    opening, resume = asyncio.Event(), asyncio.Event()
    calls: list[str] = []

    async def wait() -> None:
        opening.set()
        await resume.wait()

    def resource() -> Iterator[int]:
        calls.append("open")
        try:
            yield 1
        finally:
            calls.append("close")

    @action
    async def child(
        start: None = Depends(wait), value: int = Depends(resource)
    ) -> int:
        return value

    @action
    async def parent(value: int = Depends(resource)) -> asyncio.Task[int]:
        assert value == 1
        pending = asyncio.create_task(child())
        await opening.wait()
        return pending

    # when
    async with asyncio.timeout(2):
        pending = await parent()
        resume.set()
        with pytest.raises(FastSproutError, match="invocation has closed"):
            await pending

    # then
    assert calls == ["open", "close"]


async def test_resource_finishing_after_parent_close_is_not_delivered() -> None:
    opening = asyncio.Event()
    release = asyncio.Event()
    closed: list[tuple[BaseException | None, bool]] = []

    async def resource() -> AsyncGenerator[int, None]:
        task = asyncio.current_task()
        opening.set()
        await release.wait()
        try:
            yield 1
        finally:
            closed.append((sys.exception(), asyncio.current_task() is task))

    @action
    async def child(value: int = Depends(resource)) -> int:
        pytest.fail(f"Action received a resource after scope closed: {value}")

    @action
    async def parent() -> asyncio.Task[int]:
        pending = asyncio.create_task(child())
        await opening.wait()
        return pending

    async with asyncio.timeout(2):
        pending = await parent()
        release.set()
        with pytest.raises(
            FastSproutError, match="invocation has closed"
        ) as error:
            await pending

    assert closed == [(error.value, True)]
