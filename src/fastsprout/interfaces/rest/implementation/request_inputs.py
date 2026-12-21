"""Find request inputs in nested dependencies."""

from collections.abc import Callable, Container
from inspect import Parameter

from fastapi.params import Body, Depends, Param

from fastsprout.core.depends.marker import dependency_marker

from .path_validation import infrastructure, parameter_parts
from .providers import ProviderKey, inspect_provider, provider_key

__all__ = ["uses_request_inputs"]


def uses_request_inputs(
    provider: Callable[..., object],
    path_names: Container[str],
    visited: frozenset[ProviderKey] = frozenset(),
) -> bool:
    key = provider_key(provider)
    if key in visited or (inspected := inspect_provider(provider)) is None:
        return False
    native, hints = inspected
    visited = visited | {key}
    return any(
        uses_request_parameter(
            parameter.replace(
                annotation=hints.get(parameter.name, parameter.annotation)
            ),
            path_names,
            visited,
        )
        for parameter in native.parameters.values()
    )


def uses_request_parameter(
    parameter: Parameter,
    path_names: Container[str],
    visited: frozenset[ProviderKey],
) -> bool:
    annotation, metadata = parameter_parts(parameter)
    if (
        parameter.name in path_names
        or infrastructure(annotation)
        or isinstance(parameter.default, Param | Body)
        or any(isinstance(item, Param | Body) for item in metadata)
    ):
        return True
    marker, annotation = dependency_marker(parameter, parameter.annotation)
    if not isinstance(marker, Depends):
        return False
    child = marker.dependency or annotation
    return callable(child) and uses_request_inputs(child, path_names, visited)
