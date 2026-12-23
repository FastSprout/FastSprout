import asyncio
from collections.abc import Awaitable, Callable
from functools import partial, wraps
from inspect import isawaitable, iscoroutinefunction
from typing import cast, overload

from fastsprout.core import FastSproutError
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

    if running_loop() is not None:
        raise FastSproutError(
            "Cannot call an async function synchronously on a running "
            "event loop; use await instead"
        )
    if loop is not None and loop.is_running():
        return asyncio.run_coroutine_threadsafe(invoke(), loop).result()
    return asyncio.run(invoke())


def resolve_callable_to_sync[**S, R](
    callable: Callable[S, Awaitable[R]],
    loop: asyncio.AbstractEventLoop | None = None,
) -> Callable[S, R]:
    """Adapt an async callable for sync code; use await on a running loop."""
    if not (
        iscoroutinefunction(callable) or iscoroutinefunction(callable.__call__)
    ):
        return cast(Callable[S, R], callable)

    @wraps(callable)
    def sync_call(*args: S.args, **kwargs: S.kwargs) -> R:
        return run_synchronously(partial(callable, *args, **kwargs), loop)

    return sync_call
