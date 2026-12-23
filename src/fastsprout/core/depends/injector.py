import inspect
from collections.abc import Callable, Sequence
from functools import wraps
from typing import cast, overload
from uuid import UUID

import fastsprout.core.depends.bindings as bindings

from .errors import DependencyTypeError
from .fields import NativeFieldValue, field_values
from .marker import (
    Dependency,
    Depends,
    DependsClass,
    class_method_dependencies,
    dependency_marker,
    method_dependency,
)
from .protocols import DefaultProviderable
from .providers import (
    ProviderMap,
    Resolution,
    current_provider,
    has_provider_owner,
    provider_injectors,
    registered_provider,
    resolution_scope,
)
from .resolution import aresolve_provider, resolve_provider
from .scope import (
    async_invocation_scope,
    current_dependency_cache,
    invocation_scope,
)

__all__ = ["DependencyInjector", "Depends", "DependsClass", "inject_depends"]


class DependencyInjector:
    """Resolve Depends providers with per-call caching and callable overrides."""

    def __init__(self) -> None:
        self.dependency_providers: ProviderMap = {}
        self.dependency_overrides: ProviderMap = {}

    def provider(
        self, marker: DependsClass, annotation: object
    ) -> Callable[..., object]:
        dependency: object = marker.dependency
        if dependency is None:
            dependency = annotation
        if not callable(dependency):
            raise DependencyTypeError(
                "Depends() needs a provider or a callable annotation"
            )
        if has_provider_owner(dependency):
            return dependency
        scope = bindings.binding_scope.get()
        receiver = None if scope is None else scope.receiver
        aliases = (
            class_method_dependencies(dependency, receiver)
            if receiver is not None
            else ()
        )
        provider = registered_provider(
            dependency,
            provider_injectors(self, ambient=self is inject_depends),
            aliases,
        )
        if (
            provider is dependency
            and isinstance(dependency, type)
            and isinstance(dependency, DefaultProviderable)
        ):
            provider = dependency.__fastsprout_default_provider__
        return method_dependency(provider, receiver)

    def dependency_key[**P, R](
        self,
        provider: Callable[P, R],
        active: frozenset[Resolution] = frozenset(),
        *,
        cache: dict[object, object] | None = None,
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

    marker: bindings.MarkerReadable = staticmethod(dependency_marker)
    call_sync: bindings.SyncProviderCallable = staticmethod(bindings.call_sync)
    call_async: bindings.AsyncProviderCallable = staticmethod(
        bindings.call_async
    )

    def arguments(
        self,
        function: Callable[..., object],
        args: tuple[object, ...],
        kwargs: dict[str, object],
        supplied: inspect.BoundArguments | None = None,
        *,
        cache: dict[object, object] | None = None,
    ) -> tuple[
        inspect.BoundArguments,
        list[tuple[str, Dependency, object]],
    ]:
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
        marker: Dependency,
        annotation: object,
        cache: dict[object, object],
        active: set[Resolution],
    ) -> object:
        return resolve_provider(
            self, inject_depends, marker, annotation, cache, active
        )

    async def aresolve_dependency(
        self,
        marker: Dependency,
        annotation: object,
        cache: dict[object, object],
        active: set[Resolution],
        supplied: inspect.BoundArguments | None = None,
    ) -> object:
        current = bindings.current_bindings()
        receiver = None if current is None else current.receiver
        values = field_values.get()
        if values and receiver is not None and isinstance(marker, DependsClass):
            provider = marker.dependency or annotation
            for (owner_id, _), value in values.items():
                if (
                    owner_id == id(receiver)
                    and isinstance(value, NativeFieldValue)
                    and value.depth > 1
                    and value.provider is provider
                ):
                    return await value.get(
                        use_cache=marker.use_cache, update=marker.use_cache
                    )
        return await aresolve_provider(
            self, inject_depends, marker, annotation, cache, active, supplied
        )

    @overload
    def resolve[T](self, marker: Dependency, annotation: type[T]) -> T: ...

    @overload
    def resolve(self, marker: Dependency, annotation: object) -> object: ...

    def resolve(self, marker: Dependency, annotation: object) -> object:
        cache = current_dependency_cache()
        return self.resolve_dependency(
            marker, annotation, cache if cache is not None else {}, set()
        )

    @overload
    async def aresolve[T](
        self, marker: Dependency, annotation: type[T]
    ) -> T: ...

    @overload
    async def aresolve(
        self, marker: Dependency, annotation: object
    ) -> object: ...

    async def aresolve(self, marker: Dependency, annotation: object) -> object:
        cache = current_dependency_cache()
        return await self.aresolve_dependency(
            marker, annotation, cache if cache is not None else {}, set()
        )

    def inject(
        self,
        function: Callable[..., object],
        args: tuple[object, ...],
        kwargs: dict[str, object],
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
        function: Callable[..., object],
        args: tuple[object, ...],
        kwargs: dict[str, object],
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
            async def async_wrapper(
                *args: P.args, **kwargs: P.kwargs
            ) -> object:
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
