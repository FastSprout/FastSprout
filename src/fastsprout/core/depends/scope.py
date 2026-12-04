from asyncio import CancelledError, create_task
from collections.abc import (
    AsyncGenerator,
    AsyncIterator,
    Callable,
    Generator,
    Iterator,
)
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from contextvars import ContextVar, copy_context
from functools import partial, wraps
from typing import Any

__all__ = [
    "async_invocation_scope",
    "current_dependency_cache",
    "dependency_resources",
    "invocation_scope",
    "isolate_stream",
    "resolve_yield",
    "separate_invocations",
]

dependency_resources: ContextVar[AsyncExitStack | None] = ContextVar(
    "fastsprout_dependency_resources", default=None
)


def isolate_stream[**P, T](
    function: Callable[P, AsyncGenerator[T, None]],
) -> Callable[P, AsyncGenerator[T, None]]:
    """Keep suspended scopes out of the consumer, including during cleanup."""

    @wraps(function)
    async def iterate(
        *args: P.args, **kwargs: P.kwargs
    ) -> AsyncGenerator[T, None]:
        context = copy_context()
        iterator = function(*args, **kwargs)
        step = partial(iterator.asend, None)
        try:
            while True:
                try:
                    item = await create_task(step(), context=context)
                except StopAsyncIteration:
                    return
                step = partial(iterator.asend, None)
                try:
                    yield item
                except (Exception, CancelledError) as error:
                    step = partial(iterator.athrow, error)
        finally:
            await create_task(iterator.aclose(), context=context)

    return iterate


async def resolve_yield[T](
    value: AsyncGenerator[T, None] | Generator[T, None, None],
) -> T:
    resources = dependency_resources.get()
    if resources is None:
        raise RuntimeError("Yield dependencies require an async invocation")
    if isinstance(value, AsyncGenerator):
        return await resources.enter_async_context(
            asynccontextmanager(lambda: value)()
        )
    return resources.enter_context(contextmanager(lambda: value)())


@asynccontextmanager
async def async_invocation_scope() -> AsyncIterator[None]:
    with invocation_scope():
        if dependency_resources.get() is not None:
            yield
            return
        resources = AsyncExitStack()
        token = dependency_resources.set(resources)
        try:
            async with resources:
                yield
        finally:
            dependency_resources.reset(token)


class InvocationCache(dict[object, Any]):
    active = True


dependency_cache: ContextVar[dict[object, Any] | None] = ContextVar(
    "fastsprout_invocation_dependencies", default=None
)


@contextmanager
def separate_invocations() -> Iterator[None]:
    cache_token = dependency_cache.set(None)
    resources_token = dependency_resources.set(None)
    try:
        yield
    finally:
        dependency_resources.reset(resources_token)
        dependency_cache.reset(cache_token)


@contextmanager
def invocation_scope(*, isolate: bool = False) -> Iterator[None]:
    previous = dependency_cache.get()
    stale = isinstance(previous, InvocationCache) and not previous.active
    if previous is not None and not isolate and not stale:
        yield
        return
    cache = InvocationCache()
    token = dependency_cache.set(cache)
    resources_token = dependency_resources.set(None) if stale else None
    try:
        yield
    finally:
        cache.active = False
        dependency_cache.reset(token)
        if resources_token is not None:
            dependency_resources.reset(resources_token)


def current_dependency_cache() -> dict[object, Any] | None:
    cache = dependency_cache.get()
    return (
        None
        if isinstance(cache, InvocationCache) and not cache.active
        else cache
    )
