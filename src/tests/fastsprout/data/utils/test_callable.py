import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from threading import Event, Thread

import pytest

from fastsprout.core.types import AnyCallable
from fastsprout.data.utils.callable import (
    resolve_any_callable,
    resolve_callable_to_sync,
)
from tests.fastsprout.data.conftest import ANY_CALLABLES, ANY_EMPTY_CALLABLES


@pytest.mark.parametrize(
    "callable",
    ANY_CALLABLES,
)
async def test_resolve_any_callable(callable: AnyCallable[..., object]):
    # given
    # when
    resolved_callable = resolve_any_callable(callable)
    # then
    await resolved_callable(None)


@pytest.mark.parametrize(
    "callable",
    ANY_EMPTY_CALLABLES,
)
async def test_resolve_any_callable_empty(
    callable: AnyCallable[..., object],
):
    # given
    # when
    resolved_callable = resolve_any_callable(callable)
    # then
    await resolved_callable()


@pytest.mark.parametrize(
    "callable",
    ANY_CALLABLES,
)
async def test_resolve_callable_to_sync(callable: AnyCallable[..., object]):
    # given
    # when
    resolved_callable = resolve_callable_to_sync(callable)
    # then
    resolved_callable(None)


@pytest.mark.parametrize(
    "callable",
    ANY_EMPTY_CALLABLES,
)
async def test_resolve_callable_to_sync_empty(
    callable: AnyCallable[..., object],
):
    # given
    # when
    resolved_callable: Callable[..., object] = resolve_callable_to_sync(
        callable
    )
    # then
    resolved_callable()


async def test_resolve_callable_to_sync_runtime_error():
    # given
    async def callable():
        raise RuntimeError

    loop = asyncio.new_event_loop()
    # when
    resolved_callable = resolve_callable_to_sync(callable, loop=loop)
    loop.stop()
    # then
    with pytest.raises(RuntimeError):
        resolved_callable()


def test_resolve_callable_to_sync_with_stopped_loop() -> None:
    # given
    async def double(value: int) -> int:
        return value * 2

    loop = asyncio.new_event_loop()
    try:
        # when
        result = resolve_callable_to_sync(double, loop=loop)(21)

        # then
        assert result == 42
    finally:
        loop.close()


def test_resolve_callable_to_sync_without_event_loop() -> None:
    # given
    async def double(value: int) -> int:
        return value * 2

    # when
    with ThreadPoolExecutor(max_workers=1) as executor:
        result = executor.submit(resolve_callable_to_sync(double), 21).result()

    # then
    assert result == 42


async def test_sync_callable_executes_on_an_active_loop() -> None:
    value = ContextVar("value", default=0)
    value.set(21)

    async def double() -> int:
        return value.get() * 2

    assert resolve_callable_to_sync(double)() == 42
    assert (
        resolve_callable_to_sync(double, loop=asyncio.get_running_loop())()
        == 42
    )


async def test_sync_callable_propagates_errors_on_an_active_loop() -> None:
    async def fail() -> int:
        raise ValueError("failure")

    with pytest.raises(ValueError, match="failure"):
        resolve_callable_to_sync(fail)()


async def test_sync_callable_accepts_an_async_callable_instance() -> None:
    class Double:
        async def __call__(self, value: int) -> int:
            return value * 2

    assert resolve_callable_to_sync(Double())(21) == 42


def test_sync_callable_uses_running_loop_in_another_thread() -> None:
    loop = asyncio.new_event_loop()
    ready = Event()

    def serve() -> None:
        asyncio.set_event_loop(loop)
        loop.call_soon(ready.set)
        loop.run_forever()

    thread = Thread(target=serve)
    thread.start()
    ready.wait()
    try:

        async def running_loop() -> asyncio.AbstractEventLoop:
            return asyncio.get_running_loop()

        assert resolve_callable_to_sync(running_loop, loop=loop)() is loop
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join()
        loop.close()
