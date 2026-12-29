"""Translate multipart files to request-scoped paths for Python actions."""

from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack
from functools import partial
from inspect import Parameter, Signature
from types import UnionType
from typing import Annotated, Union, cast, get_args, get_origin

from fastapi import UploadFile
from fastapi.params import Depends, File
from pydantic import BaseModel, ValidationError, WrapValidator, create_model
from pydantic.fields import FieldInfo
from starlette.datastructures import UploadFile as FormFile

from fastsprout.core import BaseSchema, FastSproutError, Path
from fastsprout.data.files import LocalFiles
from fastsprout.interfaces.common.implementation.contract import (
    publish_signature,
)

from ..exceptions import RESTRequestValidationError
from .input_types import resolve_input_type
from .stream import shielded_resources

__all__ = ["prepare_upload"]


def reject_file_input(
    annotation: object, seen: frozenset[int] = frozenset()
) -> None:
    if id(annotation) in seen:
        return
    seen = seen | {id(annotation)}
    if isinstance(annotation, type):
        reject_file_class(annotation, seen)
    for arg in get_args(annotation):
        reject_file_input(arg, seen)


def reject_file_class(annotation: type, seen: frozenset[int]) -> None:
    if issubclass(annotation, FormFile):
        raise FastSproutError("Use fastsprout.core.Path instead of UploadFile")
    if issubclass(annotation, Path):
        raise FastSproutError("File paths must be top-level multipart fields")
    if issubclass(annotation, BaseModel):
        for field in annotation.model_fields.values():
            reject_file_input(resolve_input_type(field.annotation), seen)


def file_type(annotation: object) -> object | None:
    if annotation == list[Path] or annotation == list[Path] | None:
        return (
            list[UploadFile]
            if annotation == list[Path]
            else list[UploadFile] | None
        )
    if annotation is Path or annotation == Path | None:
        return UploadFile if annotation is Path else UploadFile | None
    reject_file_input(annotation)
    return None


async def save(value: object, exits: AsyncExitStack) -> object:
    if isinstance(value, FormFile):
        name = Path((value.filename or "").replace("\\", "/")).name
        if name in ("", "..") or any(
            ord(char) < 32 or char == ":" for char in name
        ):
            raise RESTRequestValidationError(
                [
                    {
                        "loc": ("body",),
                        "msg": "Invalid filename",
                        "type": "value_error",
                    }
                ]
            )
        return await exits.enter_async_context(
            LocalFiles.temporary_file(name, value.read, value.size)
        )
    if isinstance(value, list):
        return [await save(item, exits) for item in value]
    return value


async def materialize(
    value: object, schema: type[BaseSchema] | None, exits: AsyncExitStack
) -> object:
    if schema is None:
        return await save(value, exits)
    if not isinstance(value, BaseModel) or isinstance(value, schema):
        return value
    fields = {name: await save(item, exits) for name, item in value}
    try:
        return schema.model_validate(fields, by_name=True)
    except ValidationError as error:
        raise RESTRequestValidationError(
            [
                {**item, "loc": ("body", *item["loc"])}
                for item in error.errors(include_input=False)
            ]
        ) from error


def empty_form(
    default: object, value: object, handler: Callable[[object], object]
) -> object:
    if isinstance(value, dict) and not value:
        return default
    return handler(value)


def implicit_file(metadata: list[object]) -> File:
    field = File()
    if any(isinstance(item, FieldInfo) for item in metadata):
        merged = FieldInfo._construct(metadata)
        for name, value in merged.asdict()["attributes"].items():
            if name not in ("default", "default_factory"):
                setattr(field, name, value)
    return field


def upload_model(schema: type[BaseSchema]) -> type[BaseModel] | None:
    fields = {
        name: file_type(resolve_input_type(field.annotation))
        for name, field in schema.model_fields.items()
    }
    if not any(fields.values()):
        return None
    make_model = cast(Callable[..., type[BaseModel]], create_model)
    return make_model(
        schema.__name__ + "Multipart",
        __config__=schema.model_config,
        **{
            name: (fields[name] or field.annotation, field)
            for name, field in schema.model_fields.items()
        },
    )


def prepare_upload(parameter: Parameter, marker: object) -> Parameter | None:
    location = parameter.default if marker is None else marker
    if isinstance(location, Depends):
        return None
    resolved = resolve_input_type(parameter.annotation)
    value, *metadata = (
        get_args(resolved) if get_origin(resolved) is Annotated else (resolved,)
    )
    return file_parameter(parameter, location, value, metadata)


def file_parameter(
    parameter: Parameter,
    location: object,
    value: object,
    metadata: list[object],
) -> Parameter | None:
    args = get_args(value)
    nullable = (
        get_origin(value) in (Union, UnionType)
        and len(args) == 2
        and type(None) in args
    )
    model = next(t for t in args if t is not type(None)) if nullable else value
    schema = (
        model
        if isinstance(model, type) and issubclass(model, BaseSchema)
        else None
    )
    wire = upload_model(schema) if schema else file_type(value)
    if wire is None:
        return None
    if isinstance(location, FieldInfo) and not isinstance(location, File):
        raise FastSproutError("REST file paths require a multipart file")
    if schema and nullable and parameter.default is not Parameter.empty:
        metadata.append(WrapValidator(partial(empty_form, parameter.default)))
    if not isinstance(location, File):
        metadata.append(implicit_file(metadata))
    annotation = Annotated[wire, *metadata] if metadata else wire
    body = parameter.replace(annotation=annotation, kind=Parameter.KEYWORD_ONLY)

    return upload_dependency(parameter, value, body, schema)


def upload_dependency(
    parameter: Parameter,
    value: object,
    body: Parameter,
    schema: type[BaseSchema] | None,
) -> Parameter:
    async def upload(**values: object) -> AsyncIterator[object]:
        async with shielded_resources() as exits:
            yield await materialize(values[parameter.name], schema, exits)

    publish_signature(upload, Signature([body]))
    return parameter.replace(
        annotation=Annotated[value, Depends(upload)], default=Parameter.empty
    )
