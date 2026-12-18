"""Validate annotated actions exposed by a group."""

import collections.abc as abc
import inspect
import types
import typing
from collections.abc import Mapping

from fastsprout.actions.action import Action
from fastsprout.core.depends.annotations import signature_hints
from fastsprout.core.depends.hint_shapes import (
    without_unavailable_supplied,
)
from fastsprout.core.depends.marker import dependency_marker
from fastsprout.core.depends.signature import (
    missing_type_name,
    resolve_signature_in_order,
)
from fastsprout.core.depends.stream.worker import STREAM_SOURCE
from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.aliases import resolve_alias, resolve_type_parameters
from fastsprout.core.types.schema import Schema

from ..binding import Binding, bindings
from .callable import original_function
from .method_annotations import group_members

__all__ = ["validate_group"]


def ordered_group_hints(
    source: types.FunctionType, localns: Mapping[str, object]
) -> dict[str, object] | None:
    declared = source.__annotations__
    supplied = {
        name: None
        for name, annotation in declared.items()
        if isinstance(annotation, str)
    }
    if without_unavailable_supplied(source, supplied, localns) is None:
        return None

    def annotations() -> None:
        """Hold one annotation at a time for Python's type resolution."""

    annotations.__type_params__ = getattr(source, "__type_params__", ())

    def unresolved(annotation: object, error: NameError) -> bool:
        name = error.name
        return (
            name is not None
            and without_unavailable_supplied(
                source, {name: None}, localns, annotations={name: name}
            )
            is not None
            and missing_type_name(
                annotation, source.__globals__ | dict(localns), name
            )
        )

    return resolve_signature_in_order(
        source, annotations, declared, supplied, localns, unresolved=unresolved
    )


def schema_type(annotation: object, *, result: bool = False) -> bool:
    annotation, generics, _ = resolve_alias(annotation)
    annotation = resolve_type_parameters(annotation, generics)
    if annotation in (None, type(None)):
        return result
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin in (typing.Union, types.UnionType):
        return all(schema_type(arg, result=result) for arg in args)
    if (
        result
        and isinstance(origin, type)
        and issubclass(origin, (abc.Iterable, abc.AsyncIterable))
    ):
        return bool(args) and schema_type(args[0])
    return isinstance(annotation, type) and issubclass(annotation, Schema)


def check_annotation(
    group: type,
    name: str,
    field: str,
    annotation: object,
    *,
    result: bool,
    strict: bool,
) -> None:
    cause: NameError | None = None
    unresolved = annotation
    try:
        valid = (
            None
            if isinstance(annotation, str)
            else schema_type(annotation, result=result)
        )
    except NameError as error:
        valid = None
        cause = error
        unresolved = str(error)
    if valid is False:
        raise FastSproutError(
            f"Action {group.__qualname__}.{name} requires a Schema {field}; got {annotation!r}"
        )
    if valid is None and strict:
        raise FastSproutError(
            f"Action {group.__qualname__}.{name} has unresolved annotation for {field}: {unresolved}"
        ) from cause


def validate_group(  # noqa: C901
    group: type, *, native_binding: type[Binding], strict: bool = False
) -> None:
    if issubclass(group, Action):
        return
    for name, member in group_members(group):
        declared = (
            member.__func__
            if isinstance(member, classmethod | staticmethod)
            else member
        )
        wrapped = getattr(
            member, STREAM_SOURCE, getattr(member, "__wrapped__", member)
        )
        if any(
            isinstance(binding, native_binding)
            for binding in bindings(member, declared, wrapped)
        ):
            continue
        source = original_function(
            wrapped.__func__
            if isinstance(wrapped, classmethod | staticmethod)
            else wrapped
        )
        if source is None:
            continue
        if not callable(declared):
            declared = source
        explicit = inspect.unwrap(
            declared,
            stop=lambda value: (
                getattr(value, "__signature__", None) is not None
            ),
        )
        custom_signature = getattr(explicit, "__signature__", None) is not None
        signature = inspect.signature(declared if custom_signature else source)
        localns = {
            key: value
            for key, value in vars(group).items()
            if isinstance(value, type | typing.TypeAliasType)
        }
        try:
            ordered = (
                ordered_group_hints(source, localns)
                if not custom_signature
                else None
            )
        except (AttributeError, SyntaxError, TypeError) as error:
            raise FastSproutError(
                f"Invalid annotation for action {group.__qualname__}.{name}: {error}"
            ) from error
        try:
            hints = (
                signature_hints(declared, source, signature)
                if custom_signature
                else ordered
                if ordered is not None
                else typing.get_type_hints(
                    source, localns=localns, include_extras=True
                )
            )
        except NameError:
            hints = {
                name: parameter.annotation
                for name, parameter in signature.parameters.items()
            } | {"return": signature.return_annotation}
            for key, annotation in hints.items():
                if isinstance(annotation, str):
                    try:
                        hints[key] = eval(
                            annotation, source.__globals__, localns
                        )
                    except NameError:
                        pass
                    except (AttributeError, SyntaxError, TypeError) as error:
                        raise FastSproutError(
                            f"Invalid annotation for action {group.__qualname__}.{name}: {error}"
                        ) from error
        except (AttributeError, SyntaxError, TypeError) as error:
            raise FastSproutError(
                f"Invalid annotation for action {group.__qualname__}.{name}: {error}"
            ) from error
        parameters = list(signature.parameters.values())
        if not isinstance(member, staticmethod) and not isinstance(
            wrapped, staticmethod
        ):
            parameters = parameters[1:]
        inputs = 0
        for parameter in parameters:
            annotation = hints.get(parameter.name, parameter.annotation)
            if dependency_marker(parameter, annotation)[0] is not None:
                continue
            inputs += 1
            check_annotation(
                group,
                name,
                parameter.name,
                annotation,
                result=False,
                strict=strict,
            )
        if inputs > 1:
            raise FastSproutError(
                f"Action {group.__qualname__}.{name} requires at most one Schema input"
            )
        result = hints.get("return", signature.return_annotation)
        check_annotation(
            group, name, "result", result, result=True, strict=strict
        )
