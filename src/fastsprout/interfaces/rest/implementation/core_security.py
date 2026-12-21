"""Resolve native security dependencies inside Core providers."""

from collections.abc import Callable, Container
from dataclasses import replace
from functools import partial, update_wrapper
from inspect import Parameter

from fastapi.params import Depends

from fastsprout.core import dataclass
from fastsprout.core.depends.marker import FastSproutDepends, dependency_marker
from fastsprout.core.depends.resolver import DependencyResolvable
from fastsprout.core.exceptions import FastSproutError

from .providers import (
    ProviderKey,
    core_safe,
    effective_provider,
    inspect_provider,
    module_dependency,
    native_security,
    provider_key,
    replace_dependency,
    resolvable_dependency,
    wrap_provider,
)

__all__ = [
    "CORE_SECURITY_ATTRIBUTE",
    "CoreSecurityDependency",
    "adapt_core_security",
    "adapt_route_dependency",
    "core_override_active",
    "prepare_core_security",
    "resolve_core_override",
    "tag_core",
]

type Provider = Callable[..., object]
type ProviderCache = dict[ProviderKey, Provider]
CORE_SECURITY_ATTRIBUTE = "__fastsprout_core_security__"


@dataclass(frozen=True)
class CoreSecurityDependency:
    source: Provider
    owner: object
    marker: FastSproutDepends
    annotation: object
    initial: Provider
    initial_safe: bool
    root: bool = False
    deferred: bool = False
    exposed: bool = False
    initial_native: bool = False
    route: bool = False


class CoreProvider(partial[object]):
    __slots__ = ("cache_key",)
    cache_key: tuple[ProviderKey, int, object | None]

    def __new__(
        cls, target: Provider, source: Provider, owner: object, *, cache: bool
    ) -> "CoreProvider":
        wrapper = super().__new__(cls, target)
        wrapper.cache_key = (
            provider_key(source),
            id(owner),
            None if cache else object(),
        )
        return wrapper

    def __hash__(self) -> int:
        return hash((CoreProvider, self.cache_key))

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, CoreProvider)
            and self.cache_key == other.cache_key
        )


def tag_core(target: Provider, tag: CoreSecurityDependency) -> Provider:
    wrapped = update_wrapper(
        CoreProvider(target, tag.source, tag.owner, cache=tag.marker.use_cache),
        target,
    )
    vars(wrapped)[CORE_SECURITY_ATTRIBUTE] = tag
    return wrapped


def adapt_core_dependency(
    marker: FastSproutDepends,
    annotation: object,
    owner: object,
    overridden: Container[Provider],
    visited: frozenset[ProviderKey],
    cache: ProviderCache | None,
    *,
    route: bool = False,
) -> Depends | None:
    child = marker.dependency or annotation
    if not callable(child):
        return None
    target = effective_provider(marker, annotation, owner)
    safe = core_safe(child, owner)
    tag = CoreSecurityDependency(
        child, owner, marker, annotation, target, safe, route=route
    )
    adapted = (
        module_dependency(marker, annotation, owner)
        if safe
        else adapt_core_security(
            target, owner, overridden, visited=visited, cache=cache
        )
    )
    return Depends(tag_core(adapted, tag), use_cache=marker.use_cache)


def adapt_core_parameter(
    parameter: Parameter,
    marker: FastSproutDepends | DependencyResolvable,
    annotation: object,
    owner: object,
    overridden: Container[Provider],
    visited: frozenset[ProviderKey],
    cache: ProviderCache | None,
) -> Parameter:
    if isinstance(marker, DependencyResolvable):
        return resolvable_dependency(parameter, marker, annotation, owner)
    adapted = adapt_core_dependency(
        marker, annotation, owner, overridden, visited, cache
    )
    return (
        replace_dependency(parameter, marker, adapted)
        if adapted is not None
        else parameter
    )


def adapt_route_dependency(marker: Depends, owner: object) -> Depends:
    if not isinstance(marker, FastSproutDepends) or not callable(
        marker.dependency
    ):
        return marker
    adapted = adapt_core_dependency(
        marker, Parameter.empty, owner, (), frozenset(), None, route=True
    )
    return adapted or marker


def adapt_security_parameter(
    parameter: Parameter,
    owner: object,
    overridden: Container[Provider],
    visited: frozenset[ProviderKey],
    cache: ProviderCache | None,
) -> Parameter:
    marker, annotation = dependency_marker(parameter, parameter.annotation)
    if isinstance(marker, FastSproutDepends | DependencyResolvable):
        return adapt_core_parameter(
            parameter, marker, annotation, owner, overridden, visited, cache
        )
    if not isinstance(marker, Depends) or not callable(
        child := marker.dependency or annotation
    ):
        return parameter
    native_child = adapt_core_security(
        child, owner, overridden, visited=visited, cache=cache
    )
    native_child = wrap_provider(child, owner, native_child)
    if cache is not None:
        cache[provider_key(child)] = native_child
    if native_child is child:
        return parameter
    return replace_dependency(
        parameter, marker, replace(marker, dependency=native_child)
    )


def adapt_core_security(
    provider: Provider,
    owner: object,
    overridden: Container[Provider] = (),
    *,
    visited: frozenset[ProviderKey] = frozenset(),
    cache: ProviderCache | None = None,
) -> Provider:
    key = provider_key(provider)
    if key in visited:
        raise FastSproutError("Circular REST security dependency")
    inspected = inspect_provider(provider)
    if inspected is None:
        return provider
    native, hints = inspected
    visited = visited | {key}
    parameters = []
    changed = False
    for parameter in native.parameters.values():
        parameter = parameter.replace(
            annotation=hints.get(parameter.name, parameter.annotation)
        )
        adapted = adapt_security_parameter(
            parameter, owner, overridden, visited, cache
        )
        changed |= adapted is not parameter
        parameters.append(adapted)
    if not changed:
        return provider
    wrapped = update_wrapper(partial(provider), provider)
    vars(wrapped)["__signature__"] = native.replace(parameters=parameters)
    vars(wrapped)["__fastsprout_request_provider__"] = (provider, owner)
    return wrapped


def prepare_core_security(
    parameter: Parameter,
    owner: object,
    cache: ProviderCache | None,
    core_cache: ProviderCache | None,
) -> Parameter:
    marker, annotation = dependency_marker(parameter, parameter.annotation)
    if not isinstance(marker, FastSproutDepends) or not callable(
        provider := marker.dependency or annotation
    ):
        return parameter
    target = effective_provider(marker, annotation, owner)
    if not native_security(provider) and not native_security(
        target, resolve=partial(effective_provider, owner=owner)
    ):
        return parameter
    wrapped = core_security_root(
        provider, target, marker, annotation, owner, cache, core_cache
    )
    return replace_dependency(
        parameter, marker, Depends(wrapped, use_cache=marker.use_cache)
    )


def core_security_root(
    provider: Provider,
    target: Provider,
    marker: FastSproutDepends,
    annotation: object,
    owner: object,
    cache: ProviderCache | None,
    core_cache: ProviderCache | None,
) -> Provider:
    key = provider_key(provider)
    wrapped = (
        core_cache.get(key)
        if core_cache is not None and marker.use_cache
        else None
    )
    if wrapped is None:
        adapted = adapt_core_security(target, owner, cache=cache)
        tag = CoreSecurityDependency(
            provider, owner, marker, annotation, target, False, root=True
        )
        wrapped = tag_core(adapted, tag)
        if core_cache is not None and marker.use_cache:
            core_cache[key] = wrapped
    return wrapped


def core_override_active(tag: CoreSecurityDependency) -> bool:
    target = effective_provider(tag.marker, tag.annotation, tag.owner)
    if tag.deferred:
        return (not tag.root and target is not tag.initial) or (
            not tag.initial_native
            and native_security(
                target, resolve=partial(effective_provider, owner=tag.owner)
            )
        )
    if target is tag.initial:
        return False
    return tag.root or not tag.initial_safe or not core_safe(target, tag.owner)


def resolve_core_override(
    tag: CoreSecurityDependency, overridden: dict[Provider, Provider]
) -> Provider:
    target = effective_provider(tag.marker, tag.annotation, tag.owner)
    if (not tag.root or target is not tag.source) and core_safe(
        target, tag.owner
    ):
        marker = (
            FastSproutDepends(dependency=tag.marker.dependency, use_cache=False)
            if tag.root
            else tag.marker
        )
        return module_dependency(marker, tag.annotation, tag.owner)
    adapted = adapt_core_security(target, tag.owner, overridden)
    if tag.root:
        wrapped = update_wrapper(partial(adapted), adapted)
        vars(wrapped).pop("__fastsprout_request_provider__", None)
        return wrapped
    return adapted
