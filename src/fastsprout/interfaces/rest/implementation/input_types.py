"""Prepare aliased input types and implicit multipart schemas."""

from types import UnionType
from typing import Annotated, TypeAliasType, Union, get_args, get_origin

from fastapi._compat import sequence_types

from fastsprout.core.types.aliases import resolve_alias, resolve_type_parameters

__all__ = ["resolve_input_type"]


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
