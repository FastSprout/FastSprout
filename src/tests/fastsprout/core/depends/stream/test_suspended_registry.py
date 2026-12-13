"""The module tracks suspended streams without retaining their consumers."""

import asyncio
import sys
from collections.abc import AsyncGenerator, Awaitable, Callable, Generator
from contextlib import AsyncExitStack, ExitStack
from threading import Event, Thread
from types import TracebackType
from typing import Any
from weakref import ref

import pytest

from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends.invocation import sync_generator_dependencies
from fastsprout.core.depends.providers import ModuleProvider, provider_scope
from fastsprout.core.depends.scope import isolate_stream


async def test_failed_finalizer_can_add_a_stream_to_module_cleanup() -> None:
    failure = ValueError("finalizer failed")
    seen: list[BaseException | None] = []
    retained: AsyncGenerator[int, None] | None = None

    @isolate_stream
    async def values() -> AsyncGenerator[int, None]:
        try:
            yield 7
        finally:
            seen.append(sys.exception())

    async def open_stream(
        exc_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        nonlocal retained
        retained = values()
        await anext(retained)
        raise failure

    resources = AsyncExitStack()
    with pytest.raises(ValueError) as caught:
        with provider_scope(DependencyInjector(), resources) as provider:
            async with resources:
                resources.push_async_exit(open_stream)
                provider.close_streams_on_exit(resources, None)

    assert caught.value is failure
    assert seen == [failure]
    assert retained is not None
    with pytest.raises(FastSproutError, match="activation is closed"):
        await anext(retained)


@pytest.mark.parametrize("suppress", [False, True])
async def test_finalizer_can_add_sync_stream_from_worker_to_module_cleanup(
    suppress: bool,
) -> None:
    failure = ValueError("finalizer failed")
    seen: list[BaseException | None] = []
    retained: Generator[int, None, None] | None = None

    @sync_generator_dependencies
    def values() -> Generator[int, None, None]:
        try:
            yield 7
        except ValueError as error:
            seen.append(error)
            if not suppress:
                raise

    async def open_stream(
        exc_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        nonlocal retained
        retained = values()
        assert await asyncio.to_thread(next, retained) == 7
        raise failure

    resources = AsyncExitStack()
    with pytest.raises(ValueError) as caught:
        with provider_scope(DependencyInjector(), resources) as provider:
            async with resources:
                resources.push_async_exit(open_stream)
                provider.close_streams_on_exit(resources, None)

    assert caught.value is failure
    assert seen == [failure]
    assert retained is not None
    with pytest.raises(FastSproutError, match="activation is closed"):
        next(retained)


async def test_sync_stream_shutdown_preserves_cleanup_error() -> None:
    # given
    failure = ValueError("module failed")
    cleanup_failure = RuntimeError("stream cleanup failed")

    @sync_generator_dependencies
    def values() -> Generator[int, None, None]:
        try:
            yield 7
        except ValueError:
            raise cleanup_failure from failure

    resources = AsyncExitStack()

    # when
    with pytest.raises(RuntimeError) as caught:
        with provider_scope(DependencyInjector(), resources) as provider:
            async with resources:
                stream = values()
                assert next(stream) == 7
                provider.close_streams_on_exit(resources, failure)

    # then
    assert caught.value is cleanup_failure
    assert caught.value.__cause__ is failure


async def test_tracking_does_not_keep_abandoned_stream_alive() -> None:
    # given
    finalized = asyncio.Event()

    @isolate_stream
    async def values() -> AsyncGenerator[int, None]:
        try:
            yield 7
        finally:
            finalized.set()

    # when
    async with AsyncExitStack() as resources:
        with provider_scope(DependencyInjector(), resources):
            stream = values()
            await anext(stream)
            reference = ref(stream)
            del stream
            await asyncio.wait_for(finalized.wait(), timeout=2)

    # then
    assert reference() is None


async def test_suspended_stream_preserves_cleanup_failure() -> None:
    cleanup_error = ValueError("stream cleanup failed")

    @isolate_stream
    async def values() -> AsyncGenerator[int, None]:
        try:
            yield 7
        finally:
            raise cleanup_error

    resources = AsyncExitStack()
    with pytest.raises(ValueError) as caught:
        with provider_scope(DependencyInjector(), resources) as provider:
            async with resources:
                stream = values()
                assert await anext(stream) == 7
                failure = RuntimeError("adapter failed")
                provider.close_streams_on_exit(resources, failure)
                raise failure

    assert caught.value is cleanup_error
    assert isinstance(caught.value.__context__, RuntimeError)


@pytest.fixture
def stream_registration_barrier(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Event, Event]:
    requested, registered = Event(), Event()
    original = AsyncExitStack.push_async_callback

    def synchronize(
        stack: AsyncExitStack,
        callback: Callable[..., Awaitable[object]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        if (
            getattr(callback, "__func__", None)
            is ModuleProvider.close_suspended
        ):
            requested.set()
            assert registered.wait(timeout=5)
        return original(stack, callback, *args, **kwargs)

    monkeypatch.setattr(AsyncExitStack, "push_async_callback", synchronize)
    return requested, registered


async def test_stream_registered_from_thread_during_cleanup(
    stream_registration_barrier: tuple[Event, Event],
) -> None:
    # given
    requested, registered = stream_registration_barrier
    release = Event()
    closed: list[str] = []
    exits = AsyncExitStack()

    async def close_first(error: BaseException | None) -> None:
        closed.append("first")

    async def close_second(error: BaseException | None) -> None:
        closed.append("second")

    with (
        provider_scope(DependencyInjector(), exits) as provider,
        ExitStack() as scopes,
    ):
        scopes.enter_context(provider.suspend(close_first))

        def register() -> None:
            if requested.wait(timeout=5):
                with provider.suspend(close_second):
                    registered.set()
                    release.wait(timeout=5)

        worker = Thread(target=register)
        worker.start()
        try:
            # when
            async with exits:
                provider.close_streams_on_exit(exits, None)
        finally:
            release.set()
            worker.join(timeout=5)

    # then
    assert not worker.is_alive()
    assert closed == ["first", "second"]
