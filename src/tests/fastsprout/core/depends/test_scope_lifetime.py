import asyncio
import sys
from collections.abc import AsyncGenerator

import pytest

from fastsprout.actions import action
from fastsprout.core import (
    Context,
    Depends,
    FastSproutError,
    Schema,
    inject_depends,
)
from fastsprout.core.depends.scope import current_dependency_cache


async def test_child_action_after_parent_closes_gets_fresh_resources() -> None:
    ready = asyncio.Event()
    events: list[str] = []
    count = 0

    async def resource() -> AsyncGenerator[int, None]:
        nonlocal count
        count += 1
        events.append(f"open:{count}")
        try:
            yield count
        finally:
            events.append(f"close:{count}")

    @action
    async def child(value: int = Depends(resource)) -> int:
        return value

    @action
    async def parent(value: int = Depends(resource)) -> asyncio.Task[int]:
        assert value == 1

        async def run() -> int:
            await ready.wait()
            assert current_dependency_cache() is None
            return await child()

        return asyncio.create_task(run())

    pending = await parent()
    assert events == ["open:1", "close:1"]
    ready.set()
    assert await pending == 2
    assert events == ["open:1", "close:1", "open:2", "close:2"]


async def test_late_children_use_independent_resources_concurrently() -> None:
    ready = asyncio.Event()
    barrier = asyncio.Barrier(2)
    open_resources: set[int] = set()
    count = 0

    async def resource() -> AsyncGenerator[int, None]:
        nonlocal count
        count += 1
        number = count
        open_resources.add(number)
        try:
            yield number
        finally:
            open_resources.remove(number)

    @action
    async def child(value: int = Depends(resource)) -> int:
        await asyncio.wait_for(barrier.wait(), timeout=2)
        assert open_resources == {2, 3}
        await asyncio.wait_for(barrier.wait(), timeout=2)
        return value

    @action
    async def parent(value: int = Depends(resource)) -> list[asyncio.Task[int]]:
        assert value == 1

        async def run() -> int:
            await ready.wait()
            return await child()

        return [asyncio.create_task(run()) for _ in range(2)]

    pending = await parent()
    assert not open_resources
    ready.set()
    assert sorted(await asyncio.gather(*pending)) == [2, 3]
    assert not open_resources


async def test_late_child_cancellation_closes_its_resource() -> None:
    ready = asyncio.Event()
    started = asyncio.Event()
    events: list[str] = []

    async def resource() -> AsyncGenerator[int, None]:
        events.append("open")
        try:
            yield 7
        finally:
            events.append(type(sys.exception()).__name__)
            events.append("close")

    @action
    async def child(value: int = Depends(resource)) -> None:
        assert value == 7
        started.set()
        await asyncio.Event().wait()

    @action
    async def parent() -> asyncio.Task[None]:
        async def run() -> None:
            await ready.wait()
            await child()

        return asyncio.create_task(run())

    pending = await parent()
    ready.set()
    await asyncio.wait_for(started.wait(), timeout=2)
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending
    assert events == ["open", "CancelledError", "close"]


async def test_late_sync_invocation_has_its_own_dependency_cache() -> None:
    ready = asyncio.Event()
    calls = 0

    def provide() -> int:
        nonlocal calls
        calls += 1
        return calls

    @inject_depends
    def child(
        first: int = Depends(provide), second: int = Depends(provide)
    ) -> tuple[int, int]:
        return first, second

    @action
    async def parent(
        value: int = Depends(provide),
    ) -> asyncio.Task[tuple[int, int]]:
        assert value == 1

        async def run() -> tuple[int, int]:
            await ready.wait()
            return child()

        return asyncio.create_task(run())

    pending = await parent()
    ready.set()
    assert await pending == (2, 2)
    assert calls == 2


async def test_task_inherits_no_closed_sync_invocation_cache() -> None:
    ready = asyncio.Event()
    calls = 0

    def provide() -> int:
        nonlocal calls
        calls += 1
        return calls

    @action
    async def child(value: int = Depends(provide)) -> int:
        return value

    @inject_depends
    def parent(value: int = Depends(provide)) -> asyncio.Task[int]:
        assert value == 1

        async def run() -> int:
            await ready.wait()
            return await child()

        return asyncio.create_task(run())

    pending = parent()
    ready.set()
    assert await pending == 2
    assert calls == 2


async def test_late_child_receives_fresh_context() -> None:
    ready = asyncio.Event()
    calls = 0

    class Request(Schema): ...

    def provide() -> Request:
        nonlocal calls
        calls += 1
        return Request()

    default: Request = Context(provide)

    @action
    async def child(value: Request = default) -> Request:
        return value

    @action
    async def parent(
        value: Request = default,
    ) -> tuple[Request, asyncio.Task[Request]]:
        async def run() -> Request:
            await ready.wait()
            return await child()

        return value, asyncio.create_task(run())

    original, pending = await parent()
    ready.set()
    result = await pending

    assert result is not original
    assert calls == 2


@pytest.mark.parametrize("error", [FastSproutError, asyncio.CancelledError])
async def test_late_child_after_parent_failure_gets_fresh_resources(
    error: type[BaseException],
) -> None:
    # given
    ready = asyncio.Event()
    events: list[str] = []
    pending: asyncio.Task[int] | None = None
    count = 0

    async def resource() -> AsyncGenerator[int, None]:
        nonlocal count
        count += 1
        number = count
        events.append(f"open:{number}")
        try:
            yield number
        finally:
            events.append(f"close:{number}")

    @action
    async def child(value: int = Depends(resource)) -> int:
        return value

    @action
    async def parent(value: int = Depends(resource)) -> None:
        nonlocal pending
        assert value == 1

        async def run() -> int:
            await ready.wait()
            return await child()

        pending = asyncio.create_task(run())
        raise error()

    # when
    with pytest.raises(error):
        await parent()
    assert pending is not None
    ready.set()
    result = await pending

    # then
    assert result == 2
    assert events == ["open:1", "close:1", "open:2", "close:2"]
