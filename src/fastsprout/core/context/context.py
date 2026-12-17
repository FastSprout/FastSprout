"""Values that follow nested action calls within one invocation."""

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import cast

from fastsprout.core.depends.resolver import SchemaProvider
from fastsprout.core.depends.resource_tracking import (
    resource_resolution,
    resource_used,
    uses_resource,
)
from fastsprout.core.depends.scope import (
    cache_owner,
    context_values,
    current_dependency_cache,
    parent_cache,
    shared_cache,
)
from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.schema import Schema

__all__ = [
    "Context",
    "ContextClass",
    "aresolve_context",
    "current_context",
    "require_context_scope",
    "resolve_context",
]


class ContextClass:
    def __init__(self, provider: SchemaProvider | None = None) -> None:
        self.provider = provider

    def resolve[T: Schema](
        self,
        annotation: type[T],
        resolve_provider: Callable[[SchemaProvider], Schema],
    ) -> T:
        return resolve_context(self, annotation, resolve_provider)

    async def aresolve[T: Schema](
        self,
        annotation: type[T],
        resolve_provider: Callable[[SchemaProvider], Awaitable[Schema]],
    ) -> T:
        return await aresolve_context(self, annotation, resolve_provider)


resolving_providers: ContextVar[
    tuple[list[tuple[object, type[Schema]]], ...]
] = ContextVar("fastsprout_context_providers", default=())


class CircularContextError(FastSproutError, RuntimeError):
    """A context provider depends on its own value."""


class ContextScopeError(FastSproutError, RuntimeError):
    """A context value was requested outside an invocation."""


class MissingContextError(FastSproutError, LookupError):
    """No value or provider is available for a context type."""


class ContextTypeError(FastSproutError, TypeError):
    """A context provider returned a different type."""


@contextmanager
def resolving_context(annotation: type[Schema]) -> Iterator[None]:
    cache = require_context_scope(current_dependency_cache())
    common = shared_cache(cache)
    resolution = (common.setdefault(resolving_providers, object()), annotation)
    if any(resolution in active for active in resolving_providers.get()):
        raise CircularContextError(f"Circular context dependency: {annotation}")
    active = [resolution]
    token = resolving_providers.set((*resolving_providers.get(), active))
    try:
        yield
    finally:
        # Copied task contexts must see when this resolution finishes.
        active.clear()
        resolving_providers.reset(token)


def Context[T: Schema](  # noqa: N802  # Context follows the public Depends marker naming.
    provider: SchemaProvider[T] | None = None,
) -> T:
    """Request a typed value from the current invocation or its provider."""
    return cast(T, ContextClass(provider))


def require_context_scope[Cache](cache: Cache | None) -> Cache:
    if cache is None:
        raise ContextScopeError("Context() requires an action invocation")
    return cache


def current_context() -> dict[type[Schema], Schema]:
    cache = require_context_scope(current_dependency_cache())
    values = context_values(cache)
    if (parent := parent_cache(cache)) is None:
        return values
    inherited = values.copy()
    while parent is not None:
        for annotation, value in context_values(parent).items():
            inherited.setdefault(annotation, value)
        parent = parent_cache(parent)
    return inherited


def cached_context[T: Schema](annotation: type[T]) -> T | None:
    cache = require_context_scope(current_dependency_cache())
    while cache is not None:
        if (value := context_values(cache).get(annotation)) is not None:
            if uses_resource(cache, annotation):
                resource_used()
            return context_value(annotation, value)
        cache = parent_cache(cache)
    return None


def context_value[T: Schema](annotation: type[T], value: Schema) -> T:
    if not isinstance(value, annotation):
        raise ContextTypeError(
            f"Context provider must return {annotation.__name__}, "
            f"got {type(value).__name__}"
        )
    return value


def resolve_context[T: Schema](
    marker: ContextClass,
    annotation: type[T],
    resolve_provider: Callable[[SchemaProvider], Schema],
) -> T:
    if (value := cached_context(annotation)) is not None:
        return value
    cache = require_context_scope(current_dependency_cache())
    with resolving_context(annotation):
        if marker.provider is None:
            raise MissingContextError(f"No context value for {annotation}")
        with resource_resolution(cache, annotation):
            value = context_value(annotation, resolve_provider(marker.provider))
        context_values(cache_owner(cache, annotation))[annotation] = value
        return value


async def aresolve_context[T: Schema](
    marker: ContextClass,
    annotation: type[T],
    resolve_provider: Callable[[SchemaProvider], Awaitable[Schema]],
) -> T:
    if (value := cached_context(annotation)) is not None:
        return value
    cache = require_context_scope(current_dependency_cache())
    lock = cast(
        asyncio.Lock,
        shared_cache(cache).setdefault(
            (aresolve_context, annotation), asyncio.Lock()
        ),
    )
    with resolving_context(annotation):
        async with lock:
            if (value := cached_context(annotation)) is not None:
                return value
            if marker.provider is None:
                raise MissingContextError(f"No context value for {annotation}")
            with resource_resolution(cache, annotation):
                value = context_value(
                    annotation, await resolve_provider(marker.provider)
                )
            context_values(cache_owner(cache, annotation))[annotation] = value
            return value
