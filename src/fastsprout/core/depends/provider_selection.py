"""Select registered dependency providers."""

from collections.abc import Callable
from inspect import unwrap
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .injector import DependencyInjector

__all__ = ["is_hashable", "registered_provider"]


def is_hashable(value: object) -> bool:
    try:
        hash(value)
    except TypeError:
        return False
    return True


def registered_provider(
    dependency: Callable[..., object],
    injectors: tuple["DependencyInjector", ...],
    aliases: tuple[Callable[..., object], ...] = (),
) -> Callable[..., object]:
    for injector in injectors:
        for providers in (
            injector.dependency_overrides,
            injector.dependency_providers,
        ):
            for source in filter(
                is_hashable,
                (
                    dependency,
                    *aliases,
                    unwrap(dependency),
                ),
            ):
                if source in providers:
                    return providers[source]
    return dependency
