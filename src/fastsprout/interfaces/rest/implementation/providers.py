"""Preserve native dependency identities within a module."""

from collections.abc import AsyncIterator, Callable
from dataclasses import replace
from functools import partial, update_wrapper
from inspect import Parameter, Signature, isclass, signature, unwrap
from types import FunctionType, MethodType
from typing import Annotated, get_type_hints

from fastapi.params import Body, Depends, Param, Security
from fastapi.security.base import SecurityBase

from fastsprout.core import BaseSchema
from fastsprout.core.depends.bindings import (
    current_bindings,
    dependency_bindings,
)
from fastsprout.core.depends.injector import inject_depends
from fastsprout.core.depends.marker import (
    Dependency,
    FastSproutDepends,
    dependency_marker,
)
from fastsprout.core.depends.providers import is_hashable, use_group_provider
from fastsprout.core.depends.resolver import DependencyResolvable
from fastsprout.core.depends.scope import async_invocation_scope

from .path_validation import infrastructure, parameter_parts

__all__ = [
    "ProviderKey",
    "ProviderWrapper",
    "core_safe",
    "effective_provider",
    "inspect_provider",
    "module_dependency",
    "native_security",
    "provider_key",
    "provider_target",
    "replace_dependency",
    "resolvable_dependency",
    "shared_dependency",
    "wrap_provider",
]

type ProviderKey = Callable[..., object] | int


def module_dependency(
    marker: Dependency, annotation: object, owner: object
) -> Callable[[], AsyncIterator[object]]:
    async def resolve() -> AsyncIterator[object]:
        async with async_invocation_scope():
            with (
                use_group_provider(owner),
                dependency_bindings(current_bindings(), owner),
            ):
                result = await inject_depends.aresolve(marker, annotation)
            yield result

    return resolve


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
    if owner is None:
        return adapted
    wrapped = update_wrapper(
        ProviderWrapper(provider, owner),
        provider,
        updated=() if isclass(provider) else ("__dict__",),
    )
    if adapted is not provider:
        vars(wrapped).update(vars(adapted))
    vars(wrapped)["__fastsprout_request_provider__"] = (provider, owner)
    return wrapped


def provider_target(provider: Callable[..., object]) -> object:
    while isinstance(provider, partial):
        provider = provider.func
    if isclass(provider):
        return (
            provider if issubclass(provider, BaseSchema) else provider.__init__
        )
    try:
        provider = unwrap(
            provider,
            stop=lambda value: (
                isinstance(value, FunctionType | MethodType)
                or hasattr(value, "__signature__")
            ),
        )
    except ValueError:
        return type(provider).__call__
    if isinstance(provider, FunctionType | MethodType):
        return provider
    return type(provider).__call__


def inspect_provider(
    provider: Callable[..., object],
) -> tuple[Signature, dict[str, object]] | None:
    try:
        return signature(provider), get_type_hints(
            provider_target(provider), include_extras=True
        )
    except (TypeError, NameError, ValueError):
        return None


def native_security(
    provider: Callable[..., object],
    visited: frozenset[ProviderKey] = frozenset(),
    *,
    resolve: Callable[[FastSproutDepends, object], Callable[..., object]]
    | None = None,
) -> bool:
    if isinstance(provider, SecurityBase):
        return True
    key = provider_key(provider)
    if key in visited or (inspected := inspect_provider(provider)) is None:
        return False
    native, hints = inspected
    visited = visited | {key}
    return any(
        native_security_parameter(
            parameter,
            hints.get(parameter.name, parameter.annotation),
            visited,
            resolve,
        )
        for parameter in native.parameters.values()
    )


def native_security_parameter(
    parameter: Parameter,
    annotation: object,
    visited: frozenset[ProviderKey],
    resolve: Callable[[FastSproutDepends, object], Callable[..., object]]
    | None,
) -> bool:
    marker, annotation = dependency_marker(parameter, annotation)
    if isinstance(marker, Security):
        return True
    if not isinstance(marker, Depends):
        return False
    child = marker.dependency or annotation
    if not callable(child):
        return False
    if resolve is not None and isinstance(marker, FastSproutDepends):
        child = resolve(marker, annotation)
    return native_security(child, visited, resolve=resolve)


def effective_provider(
    marker: FastSproutDepends, annotation: object, owner: object
) -> Callable[..., object]:
    with (
        use_group_provider(owner),
        dependency_bindings(current_bindings(), owner),
    ):
        return inject_depends.provider(marker, annotation)


def core_safe(
    provider: Callable[..., object],
    owner: object,
    visited: frozenset[ProviderKey] = frozenset(),
) -> bool:
    key = provider_key(provider)
    if key in visited:
        return False
    target = effective_provider(
        FastSproutDepends(dependency=provider), Parameter.empty, owner
    )
    inspected = inspect_provider(target)
    if inspected is None:
        return False
    native, hints = inspected
    visited = visited | {key}
    return all(
        core_safe_parameter(
            parameter.replace(
                annotation=hints.get(parameter.name, parameter.annotation)
            ),
            owner,
            visited,
        )
        for parameter in native.parameters.values()
    )


def core_safe_parameter(
    parameter: Parameter, owner: object, visited: frozenset[ProviderKey]
) -> bool:
    annotation, metadata = parameter_parts(parameter)
    if (
        infrastructure(annotation)
        or isinstance(parameter.default, Param | Body)
        or any(isinstance(item, Param | Body) for item in metadata)
    ):
        return False
    marker, annotation = dependency_marker(parameter, parameter.annotation)
    if isinstance(marker, FastSproutDepends):
        child = marker.dependency or annotation
        return callable(child) and core_safe(child, owner, visited)
    return marker is None and parameter.default is not Parameter.empty


def replace_dependency(
    parameter: Parameter, marker: Dependency | Depends, native: Depends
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


def resolvable_dependency(
    parameter: Parameter,
    marker: DependencyResolvable,
    annotation: object,
    owner: object,
) -> Parameter:
    return replace_dependency(
        parameter, marker, Depends(module_dependency(marker, annotation, owner))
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
