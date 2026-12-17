"""Resolve dependencies with invocation-local caching and resource ownership."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from inspect import BoundArguments
from typing import TYPE_CHECKING, cast

import fastsprout.core.depends.bindings as bindings
from fastsprout.core.types.schema import Schema

from .marker import Dependency, DependsClass
from .providers import Resolution, current_provider, resolution_scope
from .resolver import DependencyResolvable, SchemaProvider
from .resource_tracking import read_cached, resource_resolution
from .scope import cache_hit, cache_owner

if TYPE_CHECKING:
    from .injector import DependencyInjector

__all__ = ["aresolve_provider", "resolve_provider"]


def resolve_provider(
    source: DependencyInjector,
    fallback: DependencyInjector,
    marker: Dependency,
    annotation: object,
    cache: dict[object, object],
    active: set[Resolution],
) -> object:
    if isinstance(marker, DependencyResolvable):
        return marker.resolve(
            cast(type[Schema], annotation),
            lambda provider: cast(
                Schema,
                source.resolve_dependency(
                    DependsClass(provider), annotation, cache, active
                ),
            ),
        )
    provider = source.provider(marker, annotation)
    with resolution_scope(provider, source, fallback) as injector:
        bound, dependencies = source.arguments(provider, (), {}, cache=cache)
        key = bindings.cache_key(
            (injector, current_provider.get()),
            provider,
            injector.dependency_key(provider, cache=cache),
        )
        if (hit := cache_hit(cache, key, marker.use_cache)) is not None:
            return read_cached(hit, key)
        identity = (id(provider), current_provider.get())
        bindings.enter_provider(identity, active, detail=provider)
        try:
            with resource_resolution(cache, key, cache_value=marker.use_cache):
                for name, nested, value_type in dependencies:
                    bound.arguments[name] = injector.resolve_dependency(
                        nested, value_type, cache, active
                    )
                value = source.call_sync(
                    provider,
                    bound,
                    cache=cache if marker.use_cache else None,
                    key=key,
                )
            if marker.use_cache:
                cache_owner(cache, key)[key] = value
            return value
        finally:
            active.remove(identity)


async def aresolve_provider(
    source: DependencyInjector,
    fallback: DependencyInjector,
    marker: Dependency,
    annotation: object,
    cache: dict[object, object],
    active: set[Resolution],
    supplied: BoundArguments | None = None,
) -> object:
    if isinstance(marker, DependencyResolvable):
        return await marker.aresolve(
            cast(type[Schema], annotation),
            cast(
                Callable[[SchemaProvider], Awaitable[Schema]],
                lambda provider: source.aresolve_dependency(
                    DependsClass(provider),
                    annotation,
                    cache,
                    active,
                    supplied,
                ),
            ),
        )
    provider = source.provider(marker, annotation)
    with resolution_scope(provider, source, fallback) as injector:
        bound, dependencies = source.arguments(
            provider, (), {}, supplied, cache=cache
        )
        key = bindings.cache_key(
            (injector, current_provider.get()),
            provider,
            injector.dependency_key(provider, cache=cache, supplied=supplied),
        )
        identity = (id(provider), current_provider.get())
        bindings.enter_provider(identity, active, detail=provider)
        try:
            async with bindings.cache_lock(
                cache, key, use_cache=marker.use_cache
            ):
                hit = cache_hit(cache, key, marker.use_cache)
                if hit is not None:
                    return read_cached(hit, key)
                with resource_resolution(
                    cache, key, cache_value=marker.use_cache
                ):
                    for name, nested, value_type in dependencies:
                        dependency = await injector.aresolve_dependency(
                            nested, value_type, cache, active, supplied
                        )
                        bound.arguments[name] = dependency
                    value = await source.call_async(
                        provider,
                        bound,
                        cache=cache if marker.use_cache else None,
                        key=key,
                    )
                if marker.use_cache:
                    cache_owner(cache, key)[key] = value
                return value
        finally:
            active.remove(identity)
