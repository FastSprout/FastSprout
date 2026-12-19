"""Track Core dependencies nested in native FastAPI providers."""

from collections.abc import Callable, Container, Iterator
from dataclasses import replace
from functools import partial
from inspect import Parameter, signature

from fastapi.params import Depends

from fastsprout.core.depends.marker import FastSproutDepends, dependency_marker
from fastsprout.core.depends.providers import is_hashable

from .core_security import (
    CORE_SECURITY_ATTRIBUTE,
    CoreSecurityDependency,
    adapt_core_security,
    tag_core,
)
from .providers import effective_provider, native_security, replace_dependency

__all__ = ["core_roots", "track_core_parameter"]


def track_core_parameter(
    parameter: Parameter,
    result: Parameter,
    owner: object,
    overridden: Container[Callable[..., object]] = (),
) -> Parameter:
    marker, annotation = dependency_marker(parameter, parameter.annotation)
    if not isinstance(marker, FastSproutDepends) or owner is None:
        return result
    provider = marker.dependency or annotation
    if not callable(provider) or not is_hashable(provider):
        return result
    nested, _ = dependency_marker(result, result.annotation)
    if not isinstance(nested, Depends) or not callable(nested.dependency):
        return result
    target = effective_provider(marker, annotation, owner)
    child = nested.dependency
    if provider not in overridden and native_security(
        target, resolve=partial(effective_provider, owner=owner)
    ):
        child = adapt_core_security(target, owner, overridden)
    tag = CoreSecurityDependency(
        provider,
        owner,
        marker,
        annotation,
        target,
        True,
        deferred=True,
        exposed=True,
        initial_native=native_security(provider),
    )
    wrapped = tag_core(child, tag)
    return replace_dependency(
        result, nested, replace(nested, dependency=wrapped)
    )


def dependency_children(
    target: Callable[..., object],
) -> Iterator[Callable[..., object]]:
    try:
        parameters = signature(target).parameters.values()
    except (TypeError, ValueError):
        return
    for parameter in parameters:
        marker, _ = dependency_marker(parameter, parameter.annotation)
        if isinstance(marker, Depends) and callable(marker.dependency):
            yield marker.dependency


def core_roots(
    handler: Callable[..., object],
) -> Iterator[CoreSecurityDependency]:
    visited: set[int] = set()
    pending = [handler]
    while pending:
        target = pending.pop()
        if id(target) in visited:
            continue
        visited.add(id(target))
        for provider in dependency_children(target):
            tag = getattr(provider, CORE_SECURITY_ATTRIBUTE, None)
            if isinstance(tag, CoreSecurityDependency):
                yield tag
            else:
                pending.append(provider)
