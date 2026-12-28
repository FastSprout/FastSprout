"""Execute REST actions with their native dependency scope."""

from collections.abc import Awaitable, Callable, Container
from dataclasses import replace
from functools import partial, update_wrapper, wraps
from inspect import Parameter, isawaitable, signature
from typing import get_type_hints

from fastapi.params import Depends, Query, Security
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse

from fastsprout.core import BaseSchema
from fastsprout.core.depends.fields import defer_field_owner
from fastsprout.core.depends.invocation import (
    is_dependency_stream,
    is_sync_action,
    with_dependencies,
)
from fastsprout.core.depends.marker import FastSproutDepends, dependency_marker
from fastsprout.core.depends.providers import (
    group_provider,
    is_hashable,
    use_group_provider,
)
from fastsprout.core.depends.resolver import DependencyResolvable
from fastsprout.core.depends.stream.worker import STREAM_SOURCE
from fastsprout.core.exceptions import FastSproutError, FastSproutLookupError
from fastsprout.interfaces.common.implementation.contract import (
    publish_signature,
)

from ...common.implementation.crud import CrudBodyError
from ..exceptions import HTTPException, RESTRequestValidationError
from .core_security import prepare_core_security
from .nested_security import track_core_parameter
from .path_validation import prepare_parameter
from .providers import (
    ProviderKey,
    module_dependency,
    provider_key,
    provider_target,
    replace_dependency,
    resolvable_dependency,
    wrap_provider,
)
from .request_inputs import uses_request_inputs
from .stream import retain_body

__all__ = [
    "adapt_request_provider",
    "crud_endpoint",
    "invoke_action",
    "prepare_route_parameter",
    "response_endpoint",
]


def response_endpoint(
    call: Callable[..., Awaitable[object]], native: Callable[..., object]
) -> Callable[..., Awaitable[object]]:
    @wraps(call)
    async def dispatch(**values: object) -> object:
        with defer_field_owner(native):
            result = await call(**values)
        if isinstance(result, StreamingResponse):
            retain_body(result)
        return result

    publish_signature(dispatch, signature(call))
    return dispatch


def threaded_action(
    native: Callable[..., object],
    owner: object | None,
) -> Callable[..., Awaitable[object]]:
    @wraps(native)
    async def call(*args: object, **kwargs: object) -> object:
        return await run_in_threadpool(native, *args, **kwargs)

    return with_dependencies(call, bound_owner=owner)


async def invoke_action(
    native: Callable[..., object], args: list[object], values: dict[str, object]
) -> object:
    if is_dependency_stream(native):
        if not callable(getattr(native, STREAM_SOURCE, None)):
            raise FastSproutError("REST stream is missing its source")
        return native(*args, **values)
    if is_sync_action(native):
        owner = getattr(
            native, "__self__", getattr(native, "binding_owner", None)
        )
        with use_group_provider(owner):
            return await threaded_action(native, owner)(*args, **values)
    result = native(*args, **values)
    return await result if isawaitable(result) else result


def crud_endpoint(
    call: Callable[..., Awaitable[object]],
) -> Callable[..., Awaitable[object]]:
    @wraps(call)
    async def dispatch(**values: object) -> object:
        try:
            return await call(**values)
        except FastSproutLookupError as error:
            raise HTTPException(404) from error
        except CrudBodyError as error:
            raise RESTRequestValidationError(
                [
                    {**item, "loc": ("body", *item["loc"])}
                    for item in error.details
                ]
            ) from error

    native = signature(call)
    if "filters" in native.parameters:
        parameters = dict(native.parameters)
        parameters["filters"] = parameters["filters"].replace(default=Query())
        publish_signature(
            dispatch, native.replace(parameters=list(parameters.values()))
        )
    return dispatch


def module_dependency_registered(
    dependency: Callable[..., object], owner: object
) -> bool:
    if not is_hashable(dependency):
        return False
    provider = group_provider(owner)
    if provider is None:
        return False
    injector = provider()
    return (
        dependency in injector.dependency_providers
        or dependency in injector.dependency_overrides
    )


def adapt_nested_dependency(
    parameter: Parameter,
    owner: object,
    overridden: Container[Callable[..., object]],
    visited: frozenset[ProviderKey],
    cache: dict[ProviderKey, Callable[..., object]],
) -> Parameter:
    marker, annotation = dependency_marker(parameter, parameter.annotation)
    if not isinstance(marker, Depends) or not callable(
        dependency := marker.dependency or annotation
    ):
        return parameter
    adapted: Callable[..., object]
    if isinstance(marker, FastSproutDepends) and module_dependency_registered(
        dependency, owner
    ):
        if dependency in overridden:
            return track_core_parameter(parameter, parameter, owner, overridden)
        adapted = module_dependency(marker, annotation, owner)
    else:
        adapted = adapt_request_provider(
            dependency, owner, overridden, visited=visited, cache=cache
        )
        if adapted is dependency:
            return track_core_parameter(parameter, parameter, owner, overridden)
    native = (
        Depends(adapted, use_cache=marker.use_cache)
        if isinstance(marker, FastSproutDepends)
        else replace(marker, dependency=adapted)
    )
    result = replace_dependency(parameter, marker, native)
    return track_core_parameter(parameter, result, owner, overridden)


def adapt_request_provider(
    provider: Callable[..., object],
    owner: object,
    overridden: Container[Callable[..., object]] = (),
    *,
    visited: frozenset[ProviderKey] = frozenset(),
    cache: dict[ProviderKey, Callable[..., object]] | None = None,
) -> Callable[..., object]:
    if cache is None:
        cache = {}
    key = provider_key(provider)
    if key in cache:
        return cache[key]
    if key in visited:
        return provider
    visited = visited | {key}
    adapted = adapt_provider_signature(
        provider, owner, overridden, visited, cache
    )
    adapted = wrap_provider(provider, owner, adapted)
    cache[key] = adapted
    return adapted


def adapt_provider_signature(
    provider: Callable[..., object],
    owner: object,
    overridden: Container[Callable[..., object]],
    visited: frozenset[ProviderKey],
    cache: dict[ProviderKey, Callable[..., object]],
) -> Callable[..., object]:
    target = provider_target(provider)
    try:
        native_signature = signature(provider)
        hints = get_type_hints(target, include_extras=True)
    except (TypeError, NameError, ValueError):
        return provider
    parameters = []
    changed = isinstance(provider, type) and issubclass(provider, BaseSchema)
    for parameter in native_signature.parameters.values():
        parameter = parameter.replace(
            annotation=hints.get(parameter.name, parameter.annotation)
        )
        marker, annotation = dependency_marker(parameter, parameter.annotation)
        adapted = (
            resolvable_dependency(parameter, marker, annotation, owner)
            if isinstance(marker, DependencyResolvable)
            else adapt_nested_dependency(
                parameter, owner, overridden, visited, cache
            )
        )
        changed |= adapted is not parameter
        parameters.append(adapted)
    if not changed:
        return provider
    wrapped = update_wrapper(partial(provider), provider)
    vars(wrapped)["__signature__"] = native_signature.replace(
        parameters=parameters
    )
    vars(wrapped)["__fastsprout_request_provider__"] = (provider, owner)
    return wrapped


def native_request_dependency(
    parameter: Parameter,
    path_names: Container[str],
    owner: object,
    cache: dict[ProviderKey, Callable[..., object]] | None,
) -> Parameter:
    marker, annotation = dependency_marker(parameter, parameter.annotation)
    if (
        marker is None
        and isinstance(annotation, type)
        and issubclass(annotation, BaseSchema)
        and uses_request_inputs(annotation, ())
    ):
        return parameter.replace(
            default=Depends(
                adapt_request_provider(annotation, owner, cache=cache)
            )
        )
    if not isinstance(marker, FastSproutDepends):
        return parameter
    provider = marker.dependency or annotation
    if not callable(provider):
        return parameter
    if not uses_request_inputs(provider, path_names):
        return parameter
    native = Depends(
        dependency=adapt_request_provider(provider, owner, cache=cache),
        use_cache=marker.use_cache,
    )
    return replace_dependency(parameter, marker, native)


def prepare_route_parameter(
    parameter: Parameter,
    *,
    path_names: Container[str],
    owner: object,
    cache: dict[ProviderKey, Callable[..., object]] | None = None,
    core_cache: dict[ProviderKey, Callable[..., object]] | None = None,
) -> Parameter:
    prepared = prepare_core_security(parameter, owner, cache, core_cache)
    if prepared is parameter:
        prepared = native_request_dependency(
            parameter, path_names, owner, cache
        )
    prepared = prepare_parameter(prepared)
    marker, annotation = dependency_marker(prepared, prepared.annotation)
    if isinstance(marker, Security):
        provider = marker.dependency or annotation
        if callable(provider):
            adapted = adapt_request_provider(provider, owner, cache=cache)
            if adapted is not provider:
                return replace_dependency(
                    prepared, marker, replace(marker, dependency=adapted)
                )
    return prepared
