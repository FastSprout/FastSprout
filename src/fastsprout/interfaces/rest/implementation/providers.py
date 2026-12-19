"""Preserve native dependency identities within a module."""

from collections.abc import Callable
from dataclasses import replace
from functools import partial, update_wrapper
from inspect import Parameter, isclass, ismethod
from types import FunctionType
from typing import Annotated

from fastapi.params import Depends, Security
from fastapi.security.base import SecurityBase

from fastsprout.core.depends.marker import FastSproutDepends, dependency_marker
from fastsprout.core.depends.providers import is_hashable

from .path_validation import parameter_parts

__all__ = [
    "ProviderKey",
    "ProviderWrapper",
    "provider_key",
    "provider_target",
    "replace_dependency",
    "shared_dependency",
    "wrap_provider",
]

type ProviderKey = Callable[..., object] | int


def provider_key(provider: Callable[..., object]) -> ProviderKey:
    return provider if is_hashable(provider) else id(provider)


class ProviderWrapper(partial[object]):
    __slots__ = ("cache_key",)

    cache_key: tuple[ProviderKey, int]

    def __new__(
        cls, provider: Callable[..., object], owner: object
    ) -> "ProviderWrapper":
        wrapper = super().__new__(cls, provider)
        wrapper.cache_key = (provider_key(provider), id(owner))
        return wrapper

    def __hash__(self) -> int:
        return hash(self.cache_key)

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, ProviderWrapper)
            and self.cache_key == other.cache_key
        )


def wrap_provider(
    provider: Callable[..., object],
    owner: object,
    adapted: Callable[..., object],
) -> Callable[..., object]:
    if owner is None or isinstance(provider, SecurityBase):
        return adapted
    wrapped = update_wrapper(ProviderWrapper(provider, owner), provider)
    if adapted is not provider:
        vars(wrapped).update(vars(adapted))
    vars(wrapped)["__fastsprout_request_provider__"] = (provider, owner)
    return wrapped


def provider_target(provider: Callable[..., object]) -> object:
    while isinstance(provider, partial):
        provider = provider.func
    if isclass(provider):
        return provider.__init__
    if isinstance(provider, FunctionType) or ismethod(provider):
        return provider
    return type(provider).__call__


def replace_dependency(
    parameter: Parameter, marker: FastSproutDepends | Depends, native: Depends
) -> Parameter:
    if parameter.default is marker:
        return parameter.replace(default=native)
    annotation, metadata = parameter_parts(parameter)
    return parameter.replace(
        annotation=Annotated[
            annotation,
            *(native if item is marker else item for item in metadata),
        ]
    )


def shared_dependency(
    parameter: Parameter, cache: dict[ProviderKey, Callable[..., object]]
) -> Parameter:
    marker, annotation = dependency_marker(parameter, parameter.annotation)
    if not isinstance(marker, Depends) or isinstance(
        marker, Security | FastSproutDepends
    ):
        return parameter
    provider = marker.dependency or annotation
    if not callable(provider):
        return parameter
    adapted = cache.get(provider_key(provider), provider)
    if adapted is provider:
        return parameter
    return replace_dependency(
        parameter, marker, replace(marker, dependency=adapted)
    )
