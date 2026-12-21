"""Prepare aliased input types and implicit multipart schemas."""

from collections.abc import Callable
from functools import partial
from inspect import Parameter
from types import UnionType
from typing import Annotated, TypeAliasType, Union, get_args, get_origin

from fastapi._compat import (
    is_uploadfile_or_nonable_uploadfile_annotation,
    is_uploadfile_sequence_annotation,
    sequence_types,
)
from fastapi.params import Depends, File
from pydantic import WrapValidator
from pydantic.fields import FieldInfo

from fastsprout.core.schema import BaseSchema
from fastsprout.core.types.aliases import resolve_alias, resolve_type_parameters

__all__ = ["prepare_upload", "resolve_input_type"]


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


def empty_form(
    default: object, value: object, handler: Callable[[object], object]
) -> object:
    if isinstance(value, dict) and not value:
        return default
    return handler(value)


def optional_upload_schema(annotation: object) -> object | None:
    if get_origin(annotation) not in (Union, UnionType):
        return None
    variants = get_args(annotation)
    if len(variants) != 2 or not any(item is type(None) for item in variants):
        return None
    schema = next(item for item in variants if item is not type(None))
    return schema if upload_schema(schema) else None


def implicit_file(metadata: list[object]) -> File:
    field = File()
    if any(isinstance(item, FieldInfo) for item in metadata):
        merged = FieldInfo._construct(metadata)
        for name, value in merged.asdict()["attributes"].items():
            if name not in ("default", "default_factory"):
                setattr(field, name, value)
    return field


def upload_annotation(
    parameter: Parameter,
    resolved: object,
    value: object,
    metadata: list[object],
) -> object | None:
    if (schema := optional_upload_schema(value)) is not None:
        if parameter.default is not Parameter.empty:
            metadata.append(
                WrapValidator(partial(empty_form, parameter.default))
            )
        return Annotated[schema, *metadata, implicit_file(metadata)]
    return (
        Annotated[resolved, implicit_file(metadata)]
        if upload_schema(value)
        else None
    )


def prepare_upload(parameter: Parameter, marker: object) -> Parameter:
    location = parameter.default if marker is None else marker
    if isinstance(location, Depends | FieldInfo) and not isinstance(
        location, File
    ):
        return parameter
    resolved = resolve_input_type(parameter.annotation)
    value, *metadata = (
        get_args(resolved) if get_origin(resolved) is Annotated else (resolved,)
    )
    if upload_type(value):
        return parameter.replace(annotation=resolved)
    if isinstance(location, File):
        return parameter
    annotation = upload_annotation(parameter, resolved, value, metadata)
    return (
        parameter.replace(annotation=annotation)
        if annotation is not None
        else parameter
    )
