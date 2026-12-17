import asyncio
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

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
async def test_resolve_any_callable(callable: AnyCallable[..., Any]):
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
    callable: AnyCallable[..., Any],
):
    # given
    # when
    resolved_callable: Callable[..., Awaitable[Awaitable[Any]]] = (
        resolve_any_callable(callable)
    )
    # then
    await resolved_callable()


@pytest.mark.parametrize(
    "callable",
    ANY_CALLABLES,
)
async def test_resolve_callable_to_sync(callable: AnyCallable[..., Any]):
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
    callable: AnyCallable[..., Any],
):
    # given
    # when
    resolved_callable: Callable[..., Any] = resolve_callable_to_sync(callable)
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
