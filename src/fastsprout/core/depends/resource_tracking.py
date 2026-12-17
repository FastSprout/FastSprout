"""Track cached values that depend on an invocation resource."""

from asyncio import create_task, current_task
from collections.abc import Callable, Iterator
from contextlib import (
    AbstractAsyncContextManager,
    AbstractContextManager,
    contextmanager,
)
from contextvars import Context, ContextVar
from types import TracebackType

__all__ = [
    "ContextAsyncResource",
    "ContextResource",
    "read_cached",
    "resource_resolution",
    "resource_use",
    "resource_used",
    "uses_resource",
]


class ResourceUse:
    used = False


resource_use: ContextVar[ResourceUse | None] = ContextVar(
    "fastsprout_resource_use", default=None
)


def resource_used() -> None:
    if (use := resource_use.get()) is not None:
        use.used = True


def uses_resource[V](cache: dict[object, V], key: object) -> bool:
    return cache.get((resource_use, key)) is True


def read_cached[V](cache: dict[object, V], key: object) -> V:
    if uses_resource(cache, key):
        resource_used()
    return cache[key]


@contextmanager
def resource_resolution[V](
    cache: dict[object, V | bool], key: object, *, cache_value: bool = True
) -> Iterator[None]:
    use = ResourceUse()
    token = resource_use.set(use)
    try:
        yield
    finally:
        resource_use.reset(token)
        if use.used:
            resource_used()
    if cache_value and use.used:
        cache[(resource_use, key)] = True
    elif cache_value:
        cache.pop((resource_use, key), None)


def task_context() -> Context | None:
    try:
        task = current_task()
    except RuntimeError:
        return None
    return None if task is None else task.get_context()


class ContextResource[T]:
    def __init__(
        self,
        manager: AbstractContextManager[T],
        forget: Callable[[], object] | None = None,
    ) -> None:
        self.manager = manager
        self.forget = forget
        self.context: Context | None = task_context()

    def __enter__(self) -> T:
        return self.manager.__enter__()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        try:
            if self.context is None or self.context is task_context():
                return self.manager.__exit__(exc_type, exc, traceback)
            return self.context.run(
                self.manager.__exit__, exc_type, exc, traceback
            )
        finally:
            if self.forget is not None:
                self.forget()


class ContextAsyncResource[T]:
    def __init__(
        self,
        manager: AbstractAsyncContextManager[T],
        forget: Callable[[], object] | None = None,
    ) -> None:
        self.manager = manager
        self.forget = forget
        self.context: Context | None = task_context()

    async def __aenter__(self) -> T:
        return await self.manager.__aenter__()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        async def close() -> bool | None:
            try:
                return await self.manager.__aexit__(exc_type, exc, traceback)
            finally:
                if self.forget is not None:
                    self.forget()

        if self.context is None or self.context is task_context():
            return await close()
        return await create_task(close(), context=self.context)
