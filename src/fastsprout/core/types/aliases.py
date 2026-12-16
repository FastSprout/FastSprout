"""Resolve type aliases and their parameters."""

from typing import Annotated, TypeAliasType, TypeVar, cast, get_args, get_origin

from pydantic._internal._generics import replace_types

__all__ = [
    "AliasBinding",
    "resolve_alias",
    "resolve_type_parameter",
    "resolve_type_parameters",
    "specialize_alias",
]


type AliasBinding = tuple[TypeAliasType, tuple[object, ...]]


def resolve_alias(
    annotation: object,
) -> tuple[object, list[AliasBinding], tuple[object, ...]]:
    generics: list[AliasBinding] = []
    metadata: tuple[object, ...] = ()
    seen: set[int] = set()
    while True:
        annotation, inner = alias_metadata(annotation)
        metadata = (*inner, *metadata)
        alias = get_origin(annotation) or annotation
        if not isinstance(alias, TypeAliasType) or id(annotation) in seen:
            resolved = resolve_type_parameter(annotation, generics)
            if resolved is not annotation and id(resolved) not in seen:
                seen.add(id(annotation))
                annotation = resolved
                continue
            return annotation, generics, metadata
        seen.add(id(annotation))
        if alias.__type_params__:
            generics.append((alias, get_args(annotation)))
        annotation = alias.__value__


def specialize_alias(model: object, generics: list[AliasBinding]) -> object:
    for alias, arguments in reversed(generics):
        generic = TypeAliasType.__new__(
            TypeAliasType,
            alias.__name__,
            model,
            type_params=alias.__type_params__,
        )
        model = generic[arguments] if arguments else generic
    return model


def alias_metadata(annotation: object) -> tuple[object, tuple[object, ...]]:
    if get_origin(annotation) is Annotated:
        value, *metadata = get_args(annotation)
        return value, tuple(metadata)
    return annotation, ()


def resolve_type_parameter(
    value: object, generics: list[AliasBinding]
) -> object:
    for alias, arguments in reversed(generics):
        value = next(
            (
                argument
                for parameter, argument in zip(
                    alias.__type_params__, arguments, strict=False
                )
                if value is parameter
            ),
            value,
        )
    return value


def resolve_type_parameters(
    value: object, generics: list[AliasBinding]
) -> object:
    for alias, arguments in reversed(generics):
        parameters = cast(tuple[TypeVar, ...], alias.__type_params__)
        value = replace_types(
            value, dict(zip(parameters, arguments, strict=False))
        )
    return value
