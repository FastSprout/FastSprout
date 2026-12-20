import asyncio
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from functools import partial, wraps
from inspect import isawaitable, iscoroutinefunction
from typing import cast, overload

from fastsprout.core.types.callable import AnyCallable
from fastsprout.data.types import ReducerCallable

__all__ = ["resolve_any_callable", "resolve_callable_to_sync"]


@overload
def resolve_any_callable[S, R](
    callable: AnyCallable[S, R],
) -> Callable[[S], Awaitable[R]]: ...


@overload
def resolve_any_callable[S, R](
    callable: ReducerCallable[S, R],
) -> Callable[[S, R], Awaitable[R]]: ...


def resolve_any_callable(callable):
    if iscoroutinefunction(callable):
        return callable

    @wraps(callable)
    async def wrapper(*args, **kwargs):
        result = await asyncio.to_thread(callable, *args, **kwargs)
        return await result if isawaitable(result) else result

    return wrapper


def running_loop() -> asyncio.AbstractEventLoop | None:
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None


def run_synchronously[R](
    callable: Callable[[], Awaitable[R]],
    loop: asyncio.AbstractEventLoop | None = None,
) -> R:
    async def invoke() -> R:
        return await callable()

    running = running_loop()
    if loop is not None and loop.is_running() and loop is not running:
        return asyncio.run_coroutine_threadsafe(invoke(), loop).result()
    if running is not None:

        def run() -> R:
            return asyncio.run(invoke())

        with ThreadPoolExecutor(max_workers=1) as executor:
            return executor.submit(copy_context().run, run).result()
    return asyncio.run(invoke())


def resolve_callable_to_sync[**S, R](
    callable: Callable[S, Awaitable[R]],
    loop: asyncio.AbstractEventLoop | None = None,
) -> Callable[S, R]:
    if not (
        iscoroutinefunction(callable) or iscoroutinefunction(callable.__call__)
    ):
        return cast(Callable[S, R], callable)

    @wraps(callable)
    def sync_call(*args: S.args, **kwargs: S.kwargs) -> R:
        return run_synchronously(partial(callable, *args, **kwargs), loop)

    return sync_call
