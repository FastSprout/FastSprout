"""The module tracks suspended streams without retaining their consumers."""

import asyncio
import sys
from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack
from types import TracebackType
from weakref import ref

import pytest

from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends.providers import provider_scope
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
