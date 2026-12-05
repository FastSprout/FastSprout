"""Resources opened by an awaited child close in their acquisition context."""

import asyncio
import sys
from collections.abc import AsyncIterator, Callable, Iterator
from contextvars import ContextVar

import pytest

from fastsprout.actions import action
from fastsprout.core import Depends

type Resource = Callable[[], Iterator[int] | AsyncIterator[int]]
type ResourceState = tuple[
    Resource, ContextVar[str], list[tuple[str, BaseException | None]]
]


@pytest.fixture(params=[False, True])
def resource_state(request: pytest.FixtureRequest) -> ResourceState:
    variable: ContextVar[str] = ContextVar("resource", default="unset")
    closed: list[tuple[str, BaseException | None]] = []

    def sync_resource() -> Iterator[int]:
        token = variable.set("owned")
        try:
            yield 7
        finally:
            closed.append((variable.get(), sys.exception()))
            variable.reset(token)

    async def async_resource() -> AsyncIterator[int]:
        token = variable.set("owned")
        try:
            yield 7
        finally:
            closed.append((variable.get(), sys.exception()))
            variable.reset(token)

    resource: Resource = async_resource if request.param else sync_resource
    return resource, variable, closed


class TestChildResourceContext:
    async def test_close_after_child_returns(
        self, resource_state: ResourceState
    ) -> None:
        # given
        resource, variable, closed = resource_state

        @action
        async def child(value: int = Depends(resource)) -> int:
            assert variable.get() == "owned"
            return value

        @action
        async def parent() -> int:
            result = await asyncio.create_task(child())
            assert variable.get() == "unset"
            return result

        # when
        result = await parent()

        # then
        assert result == 7
        assert closed == [("owned", None)]
        assert variable.get() == "unset"

    async def test_parent_failure_reaches_child_resource(
        self, resource_state: ResourceState
    ) -> None:
        # given
        resource, _, closed = resource_state
        error = ValueError("failure")

        @action
        async def child(value: int = Depends(resource)) -> int:
            return value

        @action
        async def parent() -> None:
            await asyncio.create_task(child())
            raise error

        # when
        with pytest.raises(ValueError) as caught:
            await parent()

        # then
        assert caught.value is error
        assert closed == [("owned", error)]

    async def test_cancelled_parent_forwards_error(
        self, resource_state: ResourceState
    ) -> None:
        # given
        resource, _, closed = resource_state
        ready = asyncio.Event()

        @action
        async def child(value: int = Depends(resource)) -> int:
            return value

        @action
        async def parent() -> None:
            await asyncio.create_task(child())
            ready.set()
            await asyncio.Event().wait()

        task = asyncio.create_task(parent())
        await ready.wait()

        # when
        task.cancel()
        with pytest.raises(asyncio.CancelledError) as caught:
            await task

        # then
        assert closed == [("owned", caught.value)]

    @pytest.mark.parametrize("asynchronous", [False, True])
    async def test_same_context_cleanup_stays_in_current_task(
        self, asynchronous: bool
    ) -> None:
        # given
        tasks: list[asyncio.Task[object] | None] = []

        def sync_resource() -> Iterator[int]:
            tasks.append(asyncio.current_task())
            try:
                yield 7
            finally:
                tasks.append(asyncio.current_task())

        async def async_resource() -> AsyncIterator[int]:
            tasks.append(asyncio.current_task())
            try:
                yield 7
            finally:
                tasks.append(asyncio.current_task())

        resource: Resource = async_resource if asynchronous else sync_resource

        @action
        async def use(value: int = Depends(resource)) -> int:
            return value

        caller = asyncio.current_task()

        # when
        result = await use()

        # then
        assert result == 7
        assert tasks == [caller, caller]

    @pytest.mark.parametrize("asynchronous", [False, True])
    async def test_cleanup_error_preserves_parent_failure(
        self, asynchronous: bool
    ) -> None:
        # given
        variable: ContextVar[str] = ContextVar("resource", default="unset")
        original = ValueError("original")
        cleanup = RuntimeError("cleanup")

        def sync_resource() -> Iterator[int]:
            token = variable.set("owned")
            try:
                yield 7
            finally:
                assert variable.get() == "owned"
                variable.reset(token)
                raise cleanup

        async def async_resource() -> AsyncIterator[int]:
            token = variable.set("owned")
            try:
                yield 7
            finally:
                assert variable.get() == "owned"
                variable.reset(token)
                raise cleanup

        resource: Resource = async_resource if asynchronous else sync_resource

        @action
        async def child(value: int = Depends(resource)) -> int:
            return value

        @action
        async def parent() -> None:
            await asyncio.create_task(child())
            raise original

        # when
        with pytest.raises(RuntimeError) as caught:
            await parent()

        # then
        assert caught.value is cleanup
        assert cleanup.__context__ is original

    async def test_parent_reuses_child_resource_while_it_is_open(
        self, resource_state: ResourceState
    ) -> None:
        resource, _, closed = resource_state

        @action
        async def read(value: int = Depends(resource)) -> int:
            assert not closed
            return value

        @action
        async def parent() -> None:
            assert await asyncio.create_task(read()) == 7
            assert await read() == 7

        await parent()

        assert closed == [("owned", None)]
