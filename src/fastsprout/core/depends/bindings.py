"""Bind dependency arguments and invoke prepared providers."""

import inspect
from collections.abc import AsyncGenerator, Callable, Generator, Iterator
from collections.abc import Hashable as RuntimeHashable
from contextlib import contextmanager
from contextvars import ContextVar
from functools import partial
from inspect import BoundArguments, Signature
from types import BuiltinFunctionType, FunctionType, MethodType
from typing import Any, Protocol
from uuid import UUID

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.protocols.ables import Hashable

from .annotations import provider_hints, provider_signature
from .errors import DependencyScopeError, DependencyTypeError
from .marker import DependsClass
from .protocols import DependencyBindable
from .providers import partial_target
from .resolver import DependencyResolvable
from .scope import (
    current_dependency_cache,
    dependency_resources,
    resolve_sync_yield,
    resolve_yield,
)

__all__ = [
    "AsyncProviderCall",
    "DependencyBindable",
    "MarkerReader",
    "SyncProviderCall",
    "bind_arguments",
    "bind_forwarded",
    "binding_scope",
    "cache_key",
    "call_async",
    "call_sync",
    "current_bindings",
    "dependency_bindings",
    "dependency_key",
    "enter_provider",
    "forwarded_values",
    "prepare_arguments",
    "provider_key",
]


class MarkerReader(Protocol):
    def __call__(
        self, parameter: inspect.Parameter, annotation: Any
    ) -> tuple[Any, Any]: ...


class SyncProviderCall(Protocol):
    def __call__(
        self,
        provider: Callable[..., Any],
        bound: BoundArguments,
        *,
        cache: dict[object, Any] | None = None,
        key: object = None,
    ) -> Any: ...


class AsyncProviderCall(Protocol):
    async def __call__(
        self,
        provider: Callable[..., Any],
        bound: BoundArguments,
        *,
        cache: dict[object, Any] | None = None,
        key: object = None,
    ) -> Any: ...


class IdentityKey[T]:
    def __init__(self, value: T) -> None:
        self.value = value

    def __hash__(self) -> int:
        return id(self.value)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, IdentityKey) and self.value is other.value


def provider_key(value: object) -> Hashable:
    if isinstance(value, RuntimeHashable):
        try:
            hash(value)
        except TypeError:
            pass
        else:
            return value
    return IdentityKey(value)


class CircularDependencyError(FastSproutError, RuntimeError):
    """A dependency provider recursively requires itself."""


class BindingScope:
    def __init__(self, bindings: DependencyBindable | None) -> None:
        self.bindings = bindings
        self.receiver: object | None = (
            None if bindings is None else bindings.receiver
        )


binding_scope: ContextVar[BindingScope | None] = ContextVar(
    "fastsprout_dependency_bindings", default=None
)


def current_bindings() -> DependencyBindable | None:
    scope = binding_scope.get()
    return None if scope is None else scope.bindings


@contextmanager
def dependency_bindings(
    bindings: DependencyBindable | None,
    receiver: object | None = None,
    has_receiver: bool = False,
) -> Iterator[None]:
    previous = current_bindings()
    scope = BindingScope(bindings)
    if receiver is not None or has_receiver:
        scope.receiver = receiver
    token = binding_scope.set(scope)
    try:
        yield
    finally:
        scope.bindings = None
        scope.receiver = None
        binding_scope.reset(token)
        cache = None if bindings is previous else current_dependency_cache()
        if cache is not None and bindings is not None:
            for key in bindings.cache_keys:
                cache.pop(key, None)


def cache_key[Injector: Hashable](
    injector: Injector, provider: object, token: UUID | None
) -> tuple[Injector, Hashable, UUID | None]:
    key = (injector, provider_key(provider), token)
    bindings = current_bindings()
    if token is not None and bindings is not None:
        bindings.cache_keys.update((key, (key, "lock")))
    return key


def bind_arguments(arguments: BoundArguments) -> None:
    bindings = current_bindings()
    if bindings is not None:
        bindings.bind(arguments)


def dependency_key[**P, R](
    signature: Signature, provider: Callable[P, R]
) -> UUID | None:
    bindings = current_bindings()
    return None if bindings is None else bindings.key(signature, provider)


def enter_provider[Provider, R](
    provider: Provider,
    active: set[Provider],
    *,
    detail: Callable[..., R] | None = None,
) -> None:
    if provider in active:
        target = provider if detail is None else detail
        name = (
            target.__qualname__
            if isinstance(
                target, FunctionType | MethodType | BuiltinFunctionType | type
            )
            else type(target).__qualname__
        )
        raise CircularDependencyError(f"Circular dependency: {name}")
    active.add(provider)


def forwarded_values(
    supplied: inspect.BoundArguments | None,
) -> dict[str, object]:
    if supplied is None:
        return {}
    return {
        name: value
        for name, value in supplied.arguments.items()
        if name != "self"
        and not isinstance(value, DependsClass | DependencyResolvable)
    }


def bind_forwarded(
    bound: inspect.BoundArguments,
    forwarded: dict[str, object],
    marker_for: MarkerReader,
) -> None:
    parameters = bound.signature.parameters
    for name in parameters.keys() & forwarded.keys():
        parameter = parameters[name]
        marker, _ = marker_for(parameter, parameter.annotation)
        if marker is None or (
            isinstance(marker, DependsClass) and marker.dependency is None
        ):
            bound.arguments.setdefault(name, forwarded[name])


def prepare_arguments(
    function: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    supplied: inspect.BoundArguments | None = None,
    *,
    cache: dict[object, Any] | None,
    marker_for: MarkerReader,
    bind_forwarded: Callable[[inspect.BoundArguments, dict[str, object]], None],
) -> tuple[inspect.BoundArguments, list[tuple[str, Any, Any]]]:
    try:
        target = inspect.unwrap(partial_target(function))
        signature = provider_signature(function, target)
    except (TypeError, ValueError) as error:
        name = getattr(function, "__qualname__", type(function).__qualname__)
        raise FastSproutError(
            f"Cannot inspect dependency provider {name}: {error}"
        ) from error
    bound = signature.bind_partial(*args, **kwargs)
    forwarded = forwarded_values(supplied)
    hints = provider_hints(
        function,
        target,
        signature,
        bound.arguments,
        cache,
        forwarded=forwarded.keys(),
    )
    parameters = [
        parameter.replace(annotation=hints.get(name, parameter.annotation))
        for name, parameter in signature.parameters.items()
    ]
    bound = inspect.BoundArguments(
        signature.replace(parameters=parameters), bound.arguments
    )
    bind_forwarded(bound, forwarded)
    bind_arguments(bound)
    dependencies = []
    for name, parameter in signature.parameters.items():
        if name in bound.arguments:
            continue
        marker, value_type = marker_for(
            parameter, hints.get(name, parameter.annotation)
        )
        if marker is not None:
            dependencies.append((name, marker, value_type))
    return bound, dependencies


def call_sync(
    provider: Callable[..., Any],
    bound: inspect.BoundArguments,
    *,
    cache: dict[object, Any] | None = None,
    key: object = None,
) -> Any:
    value = provider(*bound.args, **bound.kwargs)
    if isinstance(value, Generator):
        resources = dependency_resources.get()
        if resources is None:
            raise DependencyScopeError(
                "Yield dependencies require an async invocation"
            )
        forget = None if cache is None else partial(cache.pop, key, None)
        return resolve_sync_yield(value, resources, forget)
    if isinstance(value, AsyncGenerator) or inspect.isawaitable(value):
        if inspect.iscoroutine(value):
            value.close()
        raise DependencyTypeError("Async dependency needs async inject_depends")
    return value


async def call_async(
    provider: Callable[..., Any],
    bound: inspect.BoundArguments,
    *,
    cache: dict[object, Any] | None = None,
    key: object = None,
) -> Any:
    value = provider(*bound.args, **bound.kwargs)
    if isinstance(value, AsyncGenerator | Generator):
        forget = None if cache is None else partial(cache.pop, key, None)
        return await resolve_yield(value, forget=forget)
    if inspect.isawaitable(value):
        return await value
    return value
