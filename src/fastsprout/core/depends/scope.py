from asyncio import create_task, current_task
from collections.abc import (
    AsyncGenerator,
    AsyncIterator,
    Callable,
    Generator,
    Iterator,
)
from contextlib import (
    AbstractAsyncContextManager,
    AbstractContextManager,
    AsyncExitStack,
    ExitStack,
    asynccontextmanager,
    contextmanager,
)
from contextvars import Context, ContextVar
from types import TracebackType
from typing import Any

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.schema import Schema

from .errors import DependencyScopeError
from .providers import current_provider
from .resource_tracking import resource_use, resource_used, uses_resource
from .stream_worker import isolate_stream

__all__ = [
    "async_invocation_scope",
    "context_values",
    "current_dependency_cache",
    "dependency_resources",
    "invocation_scope",
    "isolate_stream",
    "resolve_sync_yield",
    "resolve_yield",
    "separate_invocations",
    "stream_invocation_scope",
]

type DependencyCache = dict[object, Any]


dependency_resources: ContextVar[AsyncExitStack | None] = ContextVar(
    "fastsprout_dependency_resources", default=None
)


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
        self.context = task_context()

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
        self.context = task_context()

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


class InvocationResources(AsyncExitStack):
    closed = False

    def enter_context[T](self, cm: AbstractContextManager[T]) -> T:
        self.check_open()
        return super().enter_context(cm)

    def check_open(self) -> None:
        if self.closed:
            raise FastSproutError(
                "Cannot acquire a resource after its invocation has closed"
            )

    async def enter_async_context[T](
        self, cm: AbstractAsyncContextManager[T]
    ) -> T:
        self.check_open()
        value = await cm.__aenter__()
        try:
            self.check_open()
        except FastSproutError as error:
            await cm.__aexit__(type(error), error, error.__traceback__)
            raise
        self.push_async_exit(cm)
        return value


async def resolve_yield[T](
    value: AsyncGenerator[T, None] | Generator[T, None, None],
    *,
    forget: Callable[[], object] | None = None,
) -> T:
    resources = dependency_resources.get()
    if resources is None:
        raise DependencyScopeError(
            "Yield dependencies require an async invocation"
        )
    resource_used()
    if isinstance(value, Generator):
        return resolve_sync_yield(value, resources, forget)
    owner = current_provider.get()
    manager_async = asynccontextmanager(lambda: value)()
    if owner is None:
        return await resources.enter_async_context(
            ContextAsyncResource(manager_async, forget)
        )

    @asynccontextmanager
    async def owned_async() -> AsyncIterator[T]:
        with ExitStack() as context:
            async with manager_async as result:
                try:
                    yield result
                finally:
                    context.callback(
                        current_provider.reset, current_provider.set(owner)
                    )

    return await resources.enter_async_context(
        ContextAsyncResource(owned_async(), forget)
    )


def resolve_sync_yield[T](
    value: Generator[T, None, None],
    resources: AsyncExitStack,
    forget: Callable[[], object] | None = None,
) -> T:
    owner = current_provider.get()
    manager = contextmanager(lambda: value)()
    if owner is None:
        return resources.enter_context(ContextResource(manager, forget))

    @contextmanager
    def owned_sync() -> Iterator[T]:
        with ExitStack() as context, manager as result:
            try:
                yield result
            finally:
                context.callback(
                    current_provider.reset, current_provider.set(owner)
                )

    return resources.enter_context(ContextResource(owned_sync(), forget))


@asynccontextmanager
async def async_invocation_scope() -> AsyncIterator[DependencyCache]:
    with invocation_scope() as cache:
        if dependency_resources.get() is not None:
            yield cache
            return
        resources = InvocationResources()
        token = dependency_resources.set(resources)
        try:
            async with resources:
                yield cache
        finally:
            resources.closed = True
            dependency_resources.reset(token)


class InvocationCache(dict[object, Any]):
    active = True


dependency_cache: ContextVar[DependencyCache | None] = ContextVar(
    "fastsprout_invocation_dependencies", default=None
)


@contextmanager
def separate_invocations() -> Iterator[None]:
    cache_token = dependency_cache.set(None)
    resources_token = dependency_resources.set(None)
    tracking_token = resource_use.set(None)
    try:
        yield
    finally:
        resource_use.reset(tracking_token)
        dependency_resources.reset(resources_token)
        dependency_cache.reset(cache_token)


@contextmanager
def invocation_scope(*, isolate: bool = False) -> Iterator[DependencyCache]:
    previous = dependency_cache.get()
    stale = isinstance(previous, InvocationCache) and not previous.active
    if previous is not None and not isolate and not stale:
        yield previous
        return
    cache = InvocationCache()
    token = dependency_cache.set(cache)
    resources_token = dependency_resources.set(None) if stale else None
    try:
        yield cache
    finally:
        cache.active = False
        cache.clear()
        dependency_cache.reset(token)
        if resources_token is not None:
            dependency_resources.reset(resources_token)


def current_dependency_cache() -> DependencyCache | None:
    cache = dependency_cache.get()
    return (
        None
        if isinstance(cache, InvocationCache) and not cache.active
        else cache
    )


def context_values(cache: DependencyCache) -> dict[type[Schema], Schema]:
    return cache.setdefault(context_values, {})


@asynccontextmanager
async def stream_invocation_scope() -> AsyncIterator[None]:
    parent = current_dependency_cache()
    inherited = (
        {
            annotation: value
            for annotation, value in context_values(parent).items()
            if not uses_resource(parent, annotation)
        }
        if parent is not None
        else {}
    )
    with separate_invocations():
        async with async_invocation_scope() as cache:
            context_values(cache).update(inherited)
            yield
