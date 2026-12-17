"""Execute REST actions with their native dependency scope."""

from collections.abc import Awaitable, Callable, Container
from functools import wraps
from inspect import Parameter, isawaitable, ismethod, signature
from types import FunctionType
from typing import Annotated, cast, get_type_hints

from fastapi.params import Depends
from starlette.concurrency import run_in_threadpool

from fastsprout.core.depends.invocation import (
    DependencyOwnable,
    is_dependency_stream,
    is_sync_action,
    with_dependencies,
)
from fastsprout.core.depends.marker import FastSproutDepends, dependency_marker
from fastsprout.core.depends.providers import use_group_provider
from fastsprout.core.depends.stream.action import is_original_stream
from fastsprout.core.depends.stream.worker import STREAM_SOURCE
from fastsprout.core.exceptions import FastSproutError, FastSproutLookupError

from ..crud_schema import CrudBodyError
from ..exceptions import HTTPException, RestRequestValidationError
from .path_validation import infrastructure, parameter_parts, prepare_parameter

__all__ = ["crud_endpoint", "invoke_action", "prepare_route_parameter"]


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


def native_request_dependency(
    parameter: Parameter, path_names: Container[str]
) -> Parameter:
    marker, annotation = dependency_marker(parameter, parameter.annotation)
    if not isinstance(marker, FastSproutDepends):
        return parameter
    provider = marker.dependency or annotation
    target = provider.__init__ if isinstance(provider, type) else provider
    try:
        hints = get_type_hints(target)
        path_input = any(
            name in path_names
            for name in signature(
                cast(Callable[..., object], provider)
            ).parameters
        )
    except (TypeError, NameError, ValueError):
        return parameter
    if not path_input and not any(
        infrastructure(hint) for name, hint in hints.items() if name != "return"
    ):
        return parameter
    native = Depends(dependency=marker.dependency, use_cache=marker.use_cache)
    if parameter.default is marker:
        return parameter.replace(default=native)
    annotation, metadata = parameter_parts(parameter)
    return parameter.replace(
        annotation=Annotated[
            annotation,
            *(native if item is marker else item for item in metadata),
        ]
    )


def prepare_route_parameter(
    parameter: Parameter, *, path_names: Container[str]
) -> Parameter:
    return prepare_parameter(native_request_dependency(parameter, path_names))
