"""Validate route parameters against FastAPI's dependency graph."""

from collections.abc import Iterator
from contextlib import contextmanager
from copy import copy
from inspect import Parameter, signature
from types import UnionType
from typing import (
    Annotated,
    TypeAliasType,
    Union,
    cast,
    get_args,
    get_origin,
)

from fastapi import exceptions
from fastapi._compat import (
    field_annotation_is_scalar,
    field_annotation_is_sequence,
    is_uploadfile_or_nonable_uploadfile_annotation,
    is_uploadfile_sequence_annotation,
    sequence_types,
)
from fastapi.dependencies.models import Dependant
from fastapi.params import Body, Depends, File, Param, Query
from fastapi.routing import APIRoute, APIWebSocketRoute
from fastapi.security import SecurityScopes
from pydantic import Field
from pydantic.alias_generators import to_snake
from pydantic.fields import FieldInfo
from starlette.background import BackgroundTasks
from starlette.requests import HTTPConnection
from starlette.responses import Response
from starlette.routing import BaseRoute

from fastsprout.core.depends.marker import FastSproutDepends
from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.schema import BaseSchema
from fastsprout.core.types.aliases import (
    resolve_alias,
    resolve_type_parameters,
)

from .query_models import prepare_query_fields, prepare_query_model
from .stream import response_resources

__all__ = [
    "dependency_paths",
    "infrastructure",
    "infrastructure_parameter",
    "native_registration",
    "parameter_parts",
    "prepare_parameter",
    "prepare_route",
    "query_alias",
]


def parameter_parts(parameter: Parameter) -> tuple[object, tuple[object, ...]]:
    annotation = parameter.annotation
    if isinstance(annotation, TypeAliasType):
        annotation = annotation.__value__
    if get_origin(annotation) is Annotated:
        annotation, *metadata = get_args(annotation)
        return annotation, tuple(metadata)
    return annotation, ()


def query_alias(parameter: Parameter, marker: object) -> Parameter:
    alias = to_snake(parameter.name).replace("_", "-")
    if alias == parameter.name:
        return parameter
    if isinstance(marker, Query):
        return alias_query_marker(parameter, marker, alias)
    if (
        isinstance(marker, Depends | FieldInfo)
        or infrastructure_parameter(parameter)
        or not field_annotation_is_scalar(parameter.annotation)
    ):
        return parameter
    annotation = (
        object
        if parameter.annotation is Parameter.empty
        else parameter.annotation
    )
    return parameter.replace(
        annotation=Annotated[annotation, Query(alias=alias)]
    )


def alias_query_marker(
    parameter: Parameter, marker: Query, alias: str
) -> Parameter:
    if marker.alias is not None or marker.validation_alias is not None:
        return parameter
    query = copy(marker)
    query.alias = alias
    if marker is parameter.default:
        return parameter.replace(default=query)
    annotation, metadata = parameter_parts(parameter)
    items = tuple(query if item is marker else item for item in metadata)
    return parameter.replace(
        annotation=Annotated[annotation, *items, Field(alias=alias)]
    )


def infrastructure(annotation: object) -> bool:
    return isinstance(annotation, type) and issubclass(
        annotation, (HTTPConnection, Response, BackgroundTasks, SecurityScopes)
    )


def infrastructure_parameter(parameter: Parameter) -> bool:
    return infrastructure(parameter_parts(parameter)[0])


def scalar_input(annotation: object) -> bool:
    if get_origin(annotation) is Annotated:
        annotation = get_args(annotation)[0]
    if get_origin(annotation) in (Union, UnionType):
        return all(scalar_input(item) for item in get_args(annotation))
    return infrastructure(annotation) or field_annotation_is_scalar(annotation)


def resolve_input_type(
    annotation: object, seen: frozenset[int] = frozenset()
) -> object:
    alias = get_origin(annotation) or annotation
    if isinstance(alias, TypeAliasType):
        if id(alias) in seen:
            return annotation
        seen = seen | {id(alias)}
    value, generics, metadata = resolve_alias(annotation)
    value = resolve_type_parameters(value, generics)
    origin = get_origin(value)
    if origin in (Union, UnionType):
        value = Union[  # noqa: UP007
            tuple(resolve_input_type(item, seen) for item in get_args(value))
        ]
    elif origin in sequence_types:
        value = origin[
            tuple(resolve_input_type(item, seen) for item in get_args(value))
        ]
    return Annotated[value, *metadata] if metadata else value


def prepare_query(parameter: Parameter, marker: object) -> Parameter:
    annotation, _ = parameter_parts(parameter)
    if (
        isinstance(marker, Query)
        or (marker is None and isinstance(parameter.default, Query))
    ) and not field_annotation_is_sequence(cast(type, annotation)):
        resolved = resolve_input_type(parameter.annotation)
        if field_annotation_is_sequence(cast(type, resolved)):
            return parameter.replace(annotation=resolved)
    return parameter


def prepare_upload(parameter: Parameter, marker: object) -> Parameter:
    location = parameter.default if marker is None else marker
    if isinstance(location, Depends | FieldInfo) and not isinstance(
        location, File
    ):
        return parameter
    resolved = resolve_input_type(parameter.annotation)
    value = (
        get_args(resolved)[0] if get_origin(resolved) is Annotated else resolved
    )
    if upload_type(value):
        return parameter.replace(annotation=resolved)
    if not isinstance(location, File) and upload_schema(value):
        return parameter.replace(annotation=Annotated[resolved, File()])
    return parameter


def upload_type(annotation: object) -> bool:
    return is_uploadfile_or_nonable_uploadfile_annotation(
        annotation
    ) or is_uploadfile_sequence_annotation(annotation)


def upload_schema(annotation: object) -> bool:
    return (
        isinstance(annotation, type)
        and issubclass(annotation, BaseSchema)
        and any(
            upload_type(resolve_input_type(field.annotation))
            for field in annotation.model_fields.values()
        )
    )


def prepare_parameter(parameter: Parameter) -> Parameter:
    value, generics, metadata = resolve_alias(parameter.annotation)
    marker = next(
        (
            item
            for item in reversed(metadata)
            if isinstance(item, Depends | Param | Body)
        ),
        None,
    )
    if marker is not None and isinstance(
        parameter.default, Depends | FieldInfo
    ):
        raise FastSproutError(
            f"Parameter {parameter.name!r} cannot combine a dependency or field default with an Annotated FastAPI marker"
        )
    parameter = prepare_upload(prepare_query(parameter, marker), marker)
    location = marker if marker is not None else parameter.default
    model = resolve_type_parameters(value, generics)
    parameter = prepare_query_model(parameter, location, model, metadata)
    annotation, visible = parameter_parts(parameter)
    if (
        isinstance(marker, Param | Depends | Body)
        and not isinstance(marker, FastSproutDepends)
        and not any(item is marker for item in visible)
    ):
        resolved = resolve_type_parameters(value, generics)
        return parameter.replace(annotation=Annotated[resolved, *metadata])
    if marker is None and annotation is not value and infrastructure(value):
        return parameter.replace(annotation=value)
    if (
        marker is None
        and not isinstance(parameter.default, Depends | FieldInfo)
        and field_annotation_is_scalar(parameter.annotation)
        and not scalar_input(resolve_input_type(parameter.annotation))
    ):
        return parameter.replace(
            annotation=Annotated[parameter.annotation, Body()]
        )
    return parameter


def native_route_error(error: Exception) -> bool:
    trace = error.__traceback__
    origin = ""
    while trace is not None:
        module = trace.tb_frame.f_globals.get("__name__")
        # A Pydantic validation error belongs to the code calling Pydantic.
        if isinstance(module, str) and not module.startswith(
            ("pydantic.", "pydantic_core.")
        ):
            origin = module
        trace = trace.tb_next
    return origin.startswith("fastapi.") or origin == "starlette.routing"


@contextmanager
def native_registration(method: str, path: str) -> Iterator[None]:
    try:
        yield
    except (AssertionError, ValueError, exceptions.FastAPIError) as error:
        if not native_route_error(error):
            raise
        raise FastSproutError(f"REST {method} {path}: {error}") from error


def request_dependencies(dependant: Dependant) -> Iterator[Dependant]:
    pending = [dependant]
    while pending:
        dependency = pending.pop()
        yield dependency
        pending.extend(dependency.dependencies)


def dependency_paths(dependant: Dependant) -> set[str]:
    return {
        field.alias
        for dependency in request_dependencies(dependant)
        for field in dependency.path_params
    }


def has_connection(dependant: Dependant) -> bool:
    # The internal streaming dependency cannot consume a route's path values.
    return any(
        (
            dependency.http_connection_param_name
            or dependency.request_param_name
            or dependency.websocket_param_name
        )
        for dependency in request_dependencies(dependant)
        if dependency.call is not response_resources
    )


def prepare_route(route: BaseRoute) -> None:
    if not isinstance(route, APIRoute | APIWebSocketRoute):
        raise FastSproutError("REST registration did not create an API route")
    names = set(signature(route.endpoint).parameters) | dependency_paths(
        route.dependant
    )
    missing = route.param_convertors.keys() - names
    if missing and not has_connection(route.dependant):
        raise FastSproutError(
            f"REST route {route.path!r} for {route.name} has unknown parameters: {', '.join(sorted(missing))}"
        )
    prepare_query_fields(route.dependant)
