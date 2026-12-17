from asyncio import Task, current_task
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
from contextvars import ContextVar
from typing import cast

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.schema import Schema

from .errors import DependencyScopeError
from .providers import current_provider
from .resource_tracking import (
    ContextAsyncResource,
    ContextResource,
    resource_use,
    resource_used,
    uses_resource,
)
from .stream.worker import isolate_stream

__all__ = [
    "InvocationResources",
    "async_invocation_scope",
    "cache_hit",
    "cache_owner",
    "context_values",
    "current_dependency_cache",
    "dependency_resources",
    "invocation_scope",
    "isolate_stream",
    "parent_cache",
    "resolve_sync_yield",
    "resolve_yield",
    "separate_cache",
    "separate_invocations",
    "shared_cache",
    "stream_invocation_scope",
]

type DependencyCache = dict[object, object]


dependency_resources: ContextVar[AsyncExitStack | None] = ContextVar(
    "fastsprout_dependency_resources", default=None
)


class InvocationResources(AsyncExitStack):
    closed = False

    def __init__(self, parent: "InvocationResources | None" = None) -> None:
        super().__init__()
        self.owner: Task[object] | None = current_task()
        self.parent = parent

    def enter_context[T](self, cm: AbstractContextManager[T]) -> T:
        self.check_open()
        return super().enter_context(cm)

    def check_open(self) -> None:
        if self.closed:
            raise FastSproutError(
                "Cannot acquire a resource after its invocation has closed"
            )
        if self.parent is not None:
            self.parent.check_open()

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
    parent_cache = current_dependency_cache()
    inherited = dependency_resources.get()
    child = (
        inherited
        if parent_cache is not None
        and isinstance(inherited, InvocationResources)
        and inherited.owner is not current_task()
        else None
    )
    with invocation_scope(
        parent=parent_cache if child is not None else None
    ) as cache:
        if child is None and dependency_resources.get() is not None:
            yield cache
            return
        resources = InvocationResources(child)
        token = dependency_resources.set(resources)
        try:
            async with resources:
                yield cache
        finally:
            resources.closed = True
            dependency_resources.reset(token)


class InvocationCache(dict[object, object]):
    active = True

    def __init__(self, parent: DependencyCache | None) -> None:
        super().__init__()
        self.parent = parent


dependency_cache: ContextVar[DependencyCache | None] = ContextVar(
    "fastsprout_invocation_dependencies", default=None
)


@contextmanager
def separate_cache() -> Iterator[None]:
    token = dependency_cache.set(None)
    try:
        yield
    finally:
        dependency_cache.reset(token)


@contextmanager
def separate_invocations() -> Iterator[None]:
    with separate_cache():
        resources_token = dependency_resources.set(None)
        tracking_token = resource_use.set(None)
        try:
            yield
        finally:
            resource_use.reset(tracking_token)
            dependency_resources.reset(resources_token)


@contextmanager
def invocation_scope(
    *, isolate: bool = False, parent: DependencyCache | None = None
) -> Iterator[DependencyCache]:
    previous = dependency_cache.get()
    stale = isinstance(previous, InvocationCache) and not previous.active
    if previous is not None and parent is None and not isolate and not stale:
        yield previous
        return
    cache = InvocationCache(parent)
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


def parent_cache(cache: DependencyCache) -> DependencyCache | None:
    parent = cache.parent if isinstance(cache, InvocationCache) else None
    if isinstance(parent, InvocationCache) and not parent.active:
        return None
    return parent


def cache_hit(
    cache: DependencyCache, key: object, enabled: bool
) -> DependencyCache | None:
    current: DependencyCache | None = cache if enabled else None
    while current is not None:
        if key in current:
            return current
        current = parent_cache(current)
    return None


def shared_cache(cache: DependencyCache) -> DependencyCache:
    while (parent := parent_cache(cache)) is not None:
        cache = parent
    return cache


def cache_owner(cache: DependencyCache, key: object) -> DependencyCache:
    return cache if uses_resource(cache, key) else shared_cache(cache)


def context_values(cache: DependencyCache) -> dict[type[Schema], Schema]:
    return cast(
        dict[type[Schema], Schema], cache.setdefault(context_values, {})
    )


@asynccontextmanager
async def stream_invocation_scope() -> AsyncIterator[None]:
    parent = current_dependency_cache()
    snapshot: dict[type[Schema], Schema] = {}
    seen: set[type[Schema]] = set()
    while parent is not None:
        for annotation, value in context_values(parent).items():
            if annotation not in seen and not uses_resource(parent, annotation):
                snapshot[annotation] = value
            seen.add(annotation)
        parent = parent_cache(parent)
    with separate_invocations():
        async with async_invocation_scope() as cache:
            context_values(cache).update(snapshot)
            yield
