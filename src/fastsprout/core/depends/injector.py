import inspect
from asyncio import Lock
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from functools import wraps
from typing import Any, cast
from uuid import UUID

import fastsprout.core.depends.bindings as bindings

from .errors import DependencyTypeError
from .marker import Depends, DependsClass, dependency_marker, method_dependency
from .providers import (
    ProviderMap,
    Resolution,
    current_provider,
    has_provider_owner,
    provider_injectors,
    registered_provider,
    resolution_scope,
)
from .resolver import DependencyResolvable
from .resource_tracking import read_cached, resource_resolution
from .scope import (
    async_invocation_scope,
    cache_hit,
    cache_owner,
    current_dependency_cache,
    invocation_scope,
)

__all__ = ["DependencyInjector", "Depends", "DependsClass", "inject_depends"]


class DependencyInjector:
    """Resolve Depends providers with per-call caching and callable overrides."""

    def __init__(self) -> None:
        self.dependency_providers: ProviderMap = {}
        self.dependency_overrides: ProviderMap = {}

    def provider(self, marker: Any, annotation: Any) -> Callable[..., Any]:
        dependency = marker.dependency
        if dependency is None:
            dependency = annotation
        if not callable(dependency):
            raise DependencyTypeError(
                "Depends() needs a provider or a callable annotation"
            )
        if has_provider_owner(dependency):
            return dependency
        provider = registered_provider(
            dependency, provider_injectors(self, ambient=self is inject_depends)
        )
        scope = bindings.binding_scope.get()
        receiver = None if scope is None else scope.receiver
        return method_dependency(provider, receiver)

    def dependency_key[**P, R](
        self,
        provider: Callable[P, R],
        active: frozenset[Resolution] = frozenset(),
        *,
        cache: dict[object, Any] | None = None,
        supplied: inspect.BoundArguments | None = None,
    ) -> UUID | None:
        with resolution_scope(provider, self, inject_depends) as injector:
            bindings.enter_provider(
                (id(provider), current_provider.get()),
                seen := set(active),
                detail=provider,
            )
            bound, dependencies = self.arguments(
                provider, (), {}, supplied, cache=cache
            )
            key = bindings.dependency_key(bound.signature, provider)
            for _, marker, annotation in dependencies:
                if isinstance(marker, DependsClass):
                    nested = injector.dependency_key(
                        injector.provider(marker, annotation),
                        frozenset(seen),
                        cache=cache,
                        supplied=supplied,
                    )
                    key = key or nested
            return key

    marker: bindings.MarkerReader = staticmethod(dependency_marker)
    call_sync: bindings.SyncProviderCall = staticmethod(bindings.call_sync)
    call_async: bindings.AsyncProviderCall = staticmethod(bindings.call_async)

    def arguments(
        self,
        function: Callable[..., Any],
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
        supplied: inspect.BoundArguments | None = None,
        *,
        cache: dict[object, Any] | None = None,
    ) -> tuple[inspect.BoundArguments, list[tuple[str, Any, Any]]]:
        return bindings.prepare_arguments(
            function,
            args,
            kwargs,
            supplied,
            cache=cache,
            marker_for=self.marker,
            bind_forwarded=self.bind_forwarded,
        )

    def bind(
        self,
        bound: inspect.BoundArguments,
        supplied: inspect.BoundArguments | None,
    ) -> None:
        self.bind_forwarded(bound, bindings.forwarded_values(supplied))

    def bind_forwarded(
        self,
        bound: inspect.BoundArguments,
        forwarded: dict[str, object],
    ) -> None:
        bindings.bind_forwarded(bound, forwarded, self.marker)

    def resolve_dependency(
        self,
        marker: Any,
        annotation: Any,
        cache: dict[object, Any],
        active: set[Resolution],
    ) -> Any:
        if isinstance(marker, DependencyResolvable):
            return marker.resolve(
                annotation,
                lambda provider: self.resolve_dependency(
                    DependsClass(provider), annotation, cache, active
                ),
            )
        provider = self.provider(marker, annotation)
        with resolution_scope(provider, self, inject_depends) as injector:
            bound, dependencies = self.arguments(provider, (), {}, cache=cache)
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
                with resource_resolution(
                    cache, key, cache_value=marker.use_cache
                ):
                    for name, nested, value_type in dependencies:
                        bound.arguments[name] = injector.resolve_dependency(
                            nested, value_type, cache, active
                        )
                    value = self.call_sync(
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

    async def aresolve_dependency(
        self,
        marker: Any,
        annotation: Any,
        cache: dict[object, Any],
        active: set[Resolution],
        supplied: inspect.BoundArguments | None = None,
    ) -> Any:
        if isinstance(marker, DependencyResolvable):
            return await marker.aresolve(
                annotation,
                lambda provider: self.aresolve_dependency(
                    DependsClass(provider), annotation, cache, active, supplied
                ),
            )
        provider = self.provider(marker, annotation)
        with resolution_scope(provider, self, inject_depends) as injector:
            bound, dependencies = self.arguments(
                provider, (), {}, supplied, cache=cache
            )
            key = bindings.cache_key(
                (injector, current_provider.get()),
                provider,
                injector.dependency_key(
                    provider, cache=cache, supplied=supplied
                ),
            )
            identity = (id(provider), current_provider.get())
            bindings.enter_provider(identity, active, detail=provider)
            try:
                async with (
                    cache_owner(cache, key).setdefault((key, "lock"), Lock())
                    if marker.use_cache
                    else nullcontext()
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
                        value = await self.call_async(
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

    def resolve(self, marker: Any, annotation: Any) -> Any:
        cache = current_dependency_cache()
        return self.resolve_dependency(
            marker, annotation, cache if cache is not None else {}, set()
        )

    async def aresolve(self, marker: Any, annotation: Any) -> Any:
        cache = current_dependency_cache()
        return await self.aresolve_dependency(
            marker, annotation, cache if cache is not None else {}, set()
        )

    def inject(
        self,
        function: Callable[..., Any],
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
    ) -> inspect.BoundArguments:
        bound, dependencies = self.arguments(function, args, kwargs)
        active_cache = current_dependency_cache()
        cache = {} if active_cache is None else active_cache
        active: set[Resolution] = set()
        for name, marker, value_type in dependencies:
            bound.arguments[name] = self.resolve_dependency(
                marker, value_type, cache, active
            )
        return bound

    async def ainject(
        self,
        function: Callable[..., Any],
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
        extra_dependencies: Sequence[DependsClass] = (),
        supplied: inspect.BoundArguments | None = None,
    ) -> inspect.BoundArguments:
        bound, dependencies = self.arguments(function, args, kwargs)
        cache = current_dependency_cache()
        if supplied is not None or extra_dependencies or cache is None:
            cache = {}
        active: set[Resolution] = set()
        for name, marker, value_type in dependencies:
            bound.arguments[name] = await self.aresolve_dependency(
                marker, value_type, cache, active, supplied
            )
        for dependency in extra_dependencies:
            await self.aresolve_dependency(
                dependency, None, cache, active, supplied
            )
        return bound

    def __call__[**P, R](self, function: Callable[P, R]) -> Callable[P, R]:
        if inspect.iscoroutinefunction(function):

            @wraps(function)
            async def async_wrapper(*args: P.args, **kwargs: P.kwargs) -> Any:
                async with async_invocation_scope():
                    bound = await self.ainject(function, args, kwargs)
                    return await function(*bound.args, **bound.kwargs)

            return cast(Callable[P, R], async_wrapper)

        @wraps(function)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            with invocation_scope():
                bound = self.inject(function, args, kwargs)
                return function(*bound.args, **bound.kwargs)

        return wrapper


inject_depends: DependencyInjector = DependencyInjector()
