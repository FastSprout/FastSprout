"""Prepare query-only aliases without changing application schemas."""

from collections.abc import Callable
from copy import copy, deepcopy
from functools import partial
from inspect import Parameter
from typing import Annotated, cast

import pydantic_core.core_schema as core_schema
from fastapi._compat import ModelField
from fastapi.dependencies.models import Dependant
from fastapi.params import Query
from fastapi.utils import create_model_field
from pydantic import (
    AliasChoices,
    AliasPath,
    BaseModel,
    GetCoreSchemaHandler,
    GetJsonSchemaHandler,
    ValidationInfo,
    create_model,
)
from pydantic.fields import FieldInfo
from pydantic_core import CoreSchema

from fastsprout.core import BaseSchema, FastSproutError

from ..protocols.query_validatorable import QueryValidatorable
from .query_errors import query_validator

__all__ = ["prepare_query_fields", "prepare_query_model", "query_model"]


def prepare_query_fields(dependant: Dependant) -> None:
    for dependency in dependant.dependencies:
        prepare_query_fields(dependency)
    for index, field in enumerate(dependant.query_params):
        dependant.query_params[index] = query_field(field)


def query_field(field: ModelField) -> ModelField:
    model = field.field_info.annotation
    if isinstance(model, type) and issubclass(model, BaseSchema):
        projection = query_model(model)
        if projection is not model:
            info = copy(field.field_info)
            info.annotation = projection
            field = create_model_field(
                name=field.name,
                type_=projection,
                default=info.default,
                field_info=info,
                alias=field.alias,
            )
    model = field.field_info.annotation
    native = (
        vars(model).get("__fastsprout_query_aliases__")
        if isinstance(model, type)
        else None
    )
    marker = (
        vars(model).get("__fastsprout_query_marker__")
        if isinstance(model, type)
        else None
    )
    if isinstance(native, dict) and isinstance(marker, str):
        original = cast(QueryValidatorable, field.validate)
        vars(field)["validate"] = query_validator(original, native, marker)
    return field


def prepare_query_model(
    parameter: Parameter,
    location: object,
    model: object,
    metadata: tuple[object, ...],
) -> Parameter:
    if not (
        isinstance(location, Query)
        and isinstance(model, type)
        and issubclass(model, BaseSchema)
    ):
        return parameter
    query = query_model(model)
    if query is model:
        return parameter
    return parameter.replace(
        annotation=Annotated[query, *metadata] if metadata else query
    )


def query_model(schema: type[BaseSchema]) -> type[BaseModel]:
    generator = schema.model_config.get("alias_generator")
    if generator is not None and generator is not BaseSchema.model_config.get(
        "alias_generator"
    ):
        return schema
    aliases = {
        name: name.replace("_", "-")
        for name, field in schema.model_fields.items()
        if "_" in name
        and (
            field.alias_priority == 1
            or not {"alias", "validation_alias"}.intersection(
                field._attributes_set
            )
        )
    }
    if not aliases:
        return schema
    validate_aliases(schema, aliases)
    native = {
        alias: field.validation_alias
        if isinstance(field.validation_alias, str)
        else field.alias or name
        for name, alias in aliases.items()
        for field in (schema.model_fields[name],)
    }
    return make_query_model(schema, aliases, native)


def validate_aliases(schema: type[BaseSchema], aliases: dict[str, str]) -> None:
    for name, alias in aliases.items():
        for other, field in schema.model_fields.items():
            names = (
                {aliases[other]}
                if other in aliases
                else validation_names(field, other)
            )
            if other != name and alias in names:
                raise FastSproutError(
                    f"Query fields {name!r} and {other!r} share alias {alias!r}"
                )


def validation_names(field: FieldInfo, name: str) -> set[str]:
    alias = field.validation_alias
    if isinstance(alias, str):
        return {alias}
    names = {field.alias or name}
    if isinstance(alias, AliasPath):
        paths = [alias.convert_to_aliases()]
    elif isinstance(alias, AliasChoices):
        paths = alias.convert_to_aliases()
    else:
        return names
    names.update(path[0] for path in paths if path and isinstance(path[0], str))
    return names


def normalize_input(value: object, native: dict[str, str]) -> object:
    if not isinstance(value, dict):
        return value
    result = cast(dict[str, object], value).copy()
    for alias, original in native.items():
        if alias in result:
            supplied = result.pop(alias)
            if original in result:
                result[alias] = result[original]
            result[original] = supplied
    return result


def make_query_model(
    schema: type[BaseSchema], aliases: dict[str, str], native: dict[str, str]
) -> type[BaseModel]:
    marker = f"__fastsprout_query_{id(native):x}__"

    def get_schema(
        cls: type[BaseModel], source: object, handler: GetCoreSchemaHandler
    ) -> CoreSchema:
        value = core_schema.with_info_plain_validator_function(
            partial(validate_query, schema=schema, native=native)
        )
        return core_schema.no_info_before_validator_function(
            lambda data: {marker: data},
            core_schema.no_info_after_validator_function(
                lambda data: data[marker],
                core_schema.typed_dict_schema(
                    {marker: core_schema.typed_dict_field(value)}
                ),
            ),
        )

    def get_json_schema(
        cls: type[BaseModel], source: CoreSchema, handler: GetJsonSchemaHandler
    ) -> dict[str, object]:
        result = deepcopy(
            handler.resolve_ref_schema(handler(schema.__pydantic_core_schema__))
        )
        reverse = {original: alias for alias, original in native.items()}
        properties = result.get("properties")
        if isinstance(properties, dict):
            result["properties"] = {
                reverse.get(name, name): value
                for name, value in properties.items()
            }
        required = result.get("required")
        if isinstance(required, list):
            result["required"] = [reverse.get(name, name) for name in required]
        return result

    make_model = cast(Callable[..., type[BaseModel]], create_model)
    model = make_model(
        f"{schema.__name__}QuerySchema",
        __validators__=cast(
            dict[str, Callable[..., object]],
            {
                "__get_pydantic_core_schema__": classmethod(get_schema),
                "__get_pydantic_json_schema__": classmethod(get_json_schema),
            },
        ),
        **query_fields(schema, aliases),
    )
    type.__setattr__(model, "__fastsprout_query_aliases__", native)
    type.__setattr__(model, "__fastsprout_query_marker__", marker)
    return model


def validate_query(
    value: object,
    info: ValidationInfo,
    *,
    schema: type[BaseSchema],
    native: dict[str, str],
) -> object:
    return schema.__pydantic_validator__.validate_python(
        normalize_input(value, native),
        from_attributes=True,
        context=info.context,
    )


def query_fields(
    schema: type[BaseSchema], aliases: dict[str, str]
) -> dict[str, tuple[object, FieldInfo]]:
    fields: dict[str, tuple[object, FieldInfo]] = {}
    for name, field in schema.model_fields.items():
        copied = copy(field)
        if name in aliases:
            copied.alias = aliases[name]
            copied.validation_alias = aliases[name]
            copied.alias_priority = 2
        fields[name] = (field.annotation, copied)
    return fields
