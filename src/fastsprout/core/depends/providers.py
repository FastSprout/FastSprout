"""Select module-local providers during facade construction."""

from collections.abc import Callable, Iterator
from contextlib import AsyncExitStack, contextmanager
from contextvars import ContextVar
from inspect import unwrap
from typing import TYPE_CHECKING

from fastsprout.core.exceptions import FastSproutError

if TYPE_CHECKING:
    from .injector import DependencyInjector

__all__ = [
    "current_provider",
    "provider_injectors",
    "provider_scope",
    "registered_provider",
    "separate_providers",
]

current_provider: ContextVar[Callable[[], "DependencyInjector"] | None] = (
    ContextVar("fastsprout_construction_provider", default=None)
)


@contextmanager
def separate_providers() -> Iterator[None]:
    token = current_provider.set(None)
    try:
        yield
    finally:
        current_provider.reset(token)


@contextmanager
def provider_scope(
    injector: "DependencyInjector", resources: AsyncExitStack
) -> Iterator[Callable[[], "DependencyInjector"]]:
    active = True

    def close() -> None:
        nonlocal active
        active = False

    def current() -> "DependencyInjector":
        if not active:
            raise FastSproutError("Module activation is closed")
        return injector

    resources.callback(close)
    token = current_provider.set(current)
    try:
        yield current
    finally:
        current_provider.reset(token)


def provider_injectors(
    default: "DependencyInjector", *, ambient: bool
) -> tuple["DependencyInjector", ...]:
    current = current_provider.get() if ambient else None
    if current is None:
        return (default,)
    injector = current()
    return (default,) if injector is default else (injector, default)


def is_hashable(value: object) -> bool:
    try:
        hash(value)
    except TypeError:
        return False
    return True


def registered_provider[**P, R](
    dependency: Callable[P, R], injectors: tuple["DependencyInjector", ...]
) -> Callable[P, R]:
    for injector in injectors:
        for providers in (
            injector.dependency_overrides,
            injector.dependency_providers,
        ):
            for source in filter(is_hashable, (dependency, unwrap(dependency))):
                if source in providers:
                    return providers[source]
    return dependency
