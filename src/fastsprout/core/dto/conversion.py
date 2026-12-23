"""Convert explicit schemas while preserving field visibility and supplied values."""

from pydantic import BaseModel, TypeAdapter

from ..exceptions import FastSproutAttributeError, FastSproutTypeError
from ..fields.field import Field
from ..fields.visibility import EntityVisibility
from ..types.schema import Schema
from .base import DTO, ReadDTO, ReadWriteDTO, WriteDTO

__all__ = [
    "field_names",
    "prepare_create",
    "prepare_update",
    "project_read",
    "supplied_names",
    "writable_names",
]


def field_names(
    source: type[Schema | EntityVisibility], operation: str
) -> frozenset[str]:
    if issubclass(source, DTO):
        return source.__fastsprout_definition__.allowed
    fields = {
        name: field.__fastsprout_ops__
        for base in reversed(source.__mro__)
        for name, field in vars(base).items()
        if isinstance(field, Field)
    }
    for base in reversed(source.__mro__):
        for name, field in (
            vars(base).get("__fastsprout_descriptors__", {}).items()
        ):
            fields.setdefault(name, field.__fastsprout_ops__)
    return frozenset(
        name for name, operations in fields.items() if operation in operations
    )


def project_read[R](entity: Schema | EntityVisibility, read: type[R]) -> R:
    if isinstance(entity, read):
        return entity
    if (
        not issubclass(read, DTO)
        or "read" not in read.__fastsprout_operations__
    ):
        raise FastSproutTypeError("Read projection requires a ReadDTO")
    return read(
        **{
            name: getattr(entity, name)
            for name in read.__fastsprout_definition__.allowed
        }
    )


def writable_names(entity: type[Schema | EntityVisibility]) -> frozenset[str]:
    return field_names(entity, "write")


def supplied_names(payload: Schema | EntityVisibility) -> set[str]:
    if isinstance(payload, ReadDTO | WriteDTO | ReadWriteDTO):
        return set(vars(payload))
    names = set(getattr(payload, "model_fields_set", vars(payload)))
    non_model_names = (
        vars(payload).keys() - getattr(type(payload), "model_fields", {}).keys()
    )
    return names | (non_model_names & writable_names(type(payload)))


def check_write_names[E: Schema | EntityVisibility](
    source: type[E], names: set[str]
) -> None:
    forbidden = names - writable_names(source)
    if forbidden:
        raise FastSproutAttributeError(
            f"Field {sorted(forbidden)[0]!r} is not writable"
        )


def prepare_create[E: Schema | EntityVisibility, C: Schema | EntityVisibility](
    source: type[E], schema: type[C], data: E | C
) -> E:
    if isinstance(data, source):
        return source(**vars(data)) if isinstance(data, WriteDTO) else data
    names = supplied_names(data)
    check_write_names(source, names)
    normalized = schema(**{name: getattr(data, name) for name in names})
    return source(
        **{name: getattr(normalized, name) for name in vars(normalized)}
    )


def prepare_update[E: Schema | EntityVisibility, U: Schema | EntityVisibility](
    source: type[E],
    schema: type[U],
    data: Schema | EntityVisibility,
    stored: E,
    *,
    partial: bool = False,
    merge_missing: bool = False,
) -> E:
    names = supplied_names(data)
    if isinstance(data, source):
        names &= writable_names(source)
    check_write_names(source, names)
    values = {name: getattr(data, name) for name in names}
    normalized = (
        normalize_partial(source, schema, stored, names, values)
        if merge_missing
        else schema(**values)
    )
    supplied = (
        names
        if merge_missing
        else supplied_names(normalized)
        if partial
        else set(vars(normalized))
    )
    if isinstance(normalized, source):
        supplied &= writable_names(source)
    check_write_names(source, supplied)
    values = {
        **{
            name: value
            for name, value in vars(stored).items()
            if not name.startswith("_")
        },
        **{name: getattr(normalized, name) for name in supplied},
    }
    return source(**values)


def normalize_partial[
    E: Schema | EntityVisibility,
    U: Schema | EntityVisibility,
](
    source: type[E],
    schema: type[U],
    stored: E,
    names: set[str],
    values: dict[str, object],
) -> U:
    schema_fields = (
        set(schema.model_fields)
        if issubclass(schema, BaseModel)
        else field_names(schema, "write")
        | {
            name
            for base in schema.__mro__
            for name in vars(base).get("__annotations__", {})
        }
    )
    stored_values = vars(stored)
    values = {
        **{
            name: stored_values[name]
            for name in schema_fields - names
            if name in stored_values
        },
        **values,
    }
    if not issubclass(schema, BaseModel):
        return schema(**values)
    normalized = TypeAdapter(schema).validate_python(
        {
            name: value
            for name, value in values.items()
            if name in schema.model_fields
        },
        by_name=True,
    )
    model_fields = schema.model_fields
    if issubclass(schema, source):
        for name in names - model_fields.keys():
            setattr(normalized, name, values[name])
    return normalized
