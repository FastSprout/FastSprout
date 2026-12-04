"""Optional argument bindings for nested dependency resolution."""

from collections.abc import Callable, Iterator
from collections.abc import Hashable as RuntimeHashable
from contextlib import contextmanager
from contextvars import ContextVar
from inspect import BoundArguments, Signature
from types import BuiltinFunctionType, FunctionType, MethodType
from typing import Protocol
from uuid import UUID

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.protocols.ables import Hashable

from .scope import current_dependency_cache

__all__ = [
    "DependencyBindable",
    "bind_arguments",
    "cache_key",
    "dependency_bindings",
    "dependency_key",
    "enter_provider",
    "provider_key",
]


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


class DependencyBindable(Protocol):
    cache_keys: set[Hashable]

    def bind(self, arguments: BoundArguments) -> None: ...

    def key[**P, R](
        self, signature: Signature, provider: Callable[P, R]
    ) -> UUID | None: ...


class CircularDependencyError(FastSproutError, RuntimeError):
    """A dependency provider recursively requires itself."""


current_bindings: ContextVar[DependencyBindable | None] = ContextVar(
    "fastsprout_dependency_bindings", default=None
)


@contextmanager
def dependency_bindings(bindings: DependencyBindable | None) -> Iterator[None]:
    token = current_bindings.set(bindings)
    try:
        yield
    finally:
        current_bindings.reset(token)
        cache = current_dependency_cache()
        if cache is not None and bindings is not None:
            for key in bindings.cache_keys:
                cache.pop(key, None)


def cache_key[Injector: Hashable](
    injector: Injector, provider: object, token: UUID | None
) -> tuple[Injector, Hashable, UUID | None]:
    key = (injector, provider_key(provider), token)
    bindings = current_bindings.get()
    if token is not None and bindings is not None:
        bindings.cache_keys.update((key, (key, "lock")))
    return key


def bind_arguments(arguments: BoundArguments) -> None:
    bindings = current_bindings.get()
    if bindings is not None:
        bindings.bind(arguments)


def dependency_key[**P, R](
    signature: Signature, provider: Callable[P, R]
) -> UUID | None:
    bindings = current_bindings.get()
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
