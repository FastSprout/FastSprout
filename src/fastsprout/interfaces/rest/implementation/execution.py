"""Execute REST actions with their native dependency scope."""

from collections.abc import AsyncIterator, Awaitable, Callable, Container
from dataclasses import replace
from functools import partial, update_wrapper, wraps
from inspect import Parameter, isawaitable, isclass, ismethod, signature
from types import FunctionType
from typing import Annotated, get_type_hints

from fastapi.params import Depends, Security
from starlette.concurrency import run_in_threadpool

from fastsprout.core.depends.injector import inject_depends
from fastsprout.core.depends.invocation import (
    DependencyOwnable,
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
from fastsprout.core.depends.scope import async_invocation_scope
from fastsprout.core.depends.stream.action import is_original_stream
from fastsprout.core.depends.stream.worker import STREAM_SOURCE
from fastsprout.core.exceptions import FastSproutError, FastSproutLookupError

from ..crud_schema import CrudBodyError
from ..exceptions import HTTPException, RestRequestValidationError
from .path_validation import infrastructure, parameter_parts, prepare_parameter

__all__ = [
    "adapt_request_provider",
    "crud_endpoint",
    "invoke_action",
    "prepare_route_parameter",
]

type ProviderKey = Callable[..., object] | int


async def invoke_stream(
    native: Callable[..., object], args: list[object], values: dict[str, object]
) -> object:
    owner = getattr(native, "__self__", getattr(native, "binding_owner", None))
    source = getattr(native, STREAM_SOURCE, None)
    if not callable(source):
        raise FastSproutError("REST stream is missing its source")
    if is_dependency_stream(source) and not is_original_stream(source):
        return native(*args, **values)
    if ismethod(native) and isinstance(source, FunctionType):
        source = source.__get__(native.__self__, type(native.__self__))

    @wraps(native)
    async def open_stream(*args: object, **kwargs: object) -> object:
        return source(*args, **kwargs)

    with use_group_provider(owner):
        dependencies = (
            owner.dependencies if isinstance(owner, DependencyOwnable) else ()
        )
        return await with_dependencies(open_stream, dependencies)(
            *args, **values
        )


def threaded_action(
    native: Callable[..., object],
) -> Callable[..., Awaitable[object]]:
    @wraps(native)
    async def call(*args: object, **kwargs: object) -> object:
        return await run_in_threadpool(native, *args, **kwargs)

    return with_dependencies(call)


async def invoke_action(
    native: Callable[..., object], args: list[object], values: dict[str, object]
) -> object:
    if is_dependency_stream(native) and is_original_stream(native):
        return await invoke_stream(native, args, values)
    if is_sync_action(native):
        owner = getattr(
            native, "__self__", getattr(native, "binding_owner", None)
        )
        with use_group_provider(owner):
            return await threaded_action(native)(*args, **values)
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
            raise RestRequestValidationError(
                [
                    {**item, "loc": ("body", *item["loc"])}
                    for item in error.details
                ]
            ) from error

    return dispatch


def module_dependency(
    marker: FastSproutDepends, annotation: object, owner: object
) -> Callable[[], AsyncIterator[object]]:
    async def resolve() -> AsyncIterator[object]:
        async with async_invocation_scope():
            with use_group_provider(owner):
                result = await inject_depends.aresolve(marker, annotation)
            yield result

    return resolve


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


def provider_target(provider: Callable[..., object]) -> object:
    while isinstance(provider, partial):
        provider = provider.func
    if isclass(provider):
        return provider.__init__
    if isinstance(provider, FunctionType) or ismethod(provider):
        return provider
    return type(provider).__call__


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
            return parameter
        adapted = module_dependency(marker, annotation, owner)
    else:
        adapted = adapt_request_provider(
            dependency, owner, overridden, visited=visited, cache=cache
        )
        if adapted is dependency:
            return parameter
    native = (
        Depends(adapted, use_cache=marker.use_cache)
        if isinstance(marker, FastSproutDepends)
        else replace(marker, dependency=adapted)
    )
    return replace_dependency(parameter, marker, native)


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
    key = provider if is_hashable(provider) else id(provider)
    if key in cache:
        return cache[key]
    if key in visited:
        return provider
    visited = visited | {key}
    adapted = adapt_provider_signature(
        provider, owner, overridden, visited, cache
    )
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
    changed = False
    for parameter in native_signature.parameters.values():
        parameter = parameter.replace(
            annotation=hints.get(parameter.name, parameter.annotation)
        )
        adapted = adapt_nested_dependency(
            parameter, owner, overridden, visited, cache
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
    parameter: Parameter, path_names: Container[str], owner: object
) -> Parameter:
    marker, annotation = dependency_marker(parameter, parameter.annotation)
    if not isinstance(marker, FastSproutDepends):
        return parameter
    provider = marker.dependency or annotation
    if not callable(provider):
        return parameter
    target = provider_target(provider)
    try:
        hints = get_type_hints(target)
        path_input = any(
            name in path_names for name in signature(provider).parameters
        )
    except (TypeError, NameError, ValueError):
        return parameter
    if not path_input and not any(
        infrastructure(hint) for name, hint in hints.items() if name != "return"
    ):
        return parameter
    native = Depends(
        dependency=adapt_request_provider(provider, owner),
        use_cache=marker.use_cache,
    )
    return replace_dependency(parameter, marker, native)


def prepare_route_parameter(
    parameter: Parameter, *, path_names: Container[str], owner: object
) -> Parameter:
    prepared = prepare_parameter(
        native_request_dependency(parameter, path_names, owner)
    )
    marker, annotation = dependency_marker(prepared, prepared.annotation)
    if isinstance(marker, Security):
        provider = marker.dependency or annotation
        if callable(provider):
            adapted = adapt_request_provider(provider, owner)
            if adapted is not provider:
                return replace_dependency(
                    prepared, marker, replace(marker, dependency=adapted)
                )
    return prepared
