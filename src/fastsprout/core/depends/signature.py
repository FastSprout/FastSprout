"""Resolve effective callable signature annotations."""

import ast
import inspect
import typing
from collections.abc import Callable, Mapping
from functools import partial
from types import FunctionType
from typing import cast, get_args, get_origin, get_type_hints

from .hint_shapes import (
    receiver_namespace,
    signature_owner,
    simple_annotation_name,
    type_arguments,
    without_unavailable_supplied,
)
from .providers import partial_target

__all__ = ["missing_type_name", "resolve_signature_in_order", "signature_hints"]


def missing_type_name(
    annotation: object, namespace: dict[str, object], name: str
) -> bool:
    if isinstance(annotation, typing.ForwardRef):
        if annotation.__forward_module__ is not None:
            return False
        annotation = annotation.__forward_arg__
    if isinstance(annotation, str):
        expression = ast.parse(annotation, mode="eval").body
        return expression_has_type_name(expression, namespace, name)
    origin = get_origin(annotation)
    if origin is typing.Literal:
        return False
    args = get_args(annotation)
    return any(
        missing_type_name(part, namespace, name)
        for part in (args[:1] if origin is typing.Annotated else args)
    )


def expression_has_type_name(
    expression: ast.expr, namespace: dict[str, object], name: str
) -> bool:
    match expression:
        case ast.Name(id=identifier):
            return identifier == name
        case ast.Constant(value=str(source)):
            return missing_type_name(source, namespace, name)
        case ast.Attribute(value=owner) | ast.Subscript(value=owner):
            if expression_has_type_name(owner, namespace, name):
                return True
    return any(
        expression_has_type_name(part, namespace, name)
        for part in type_arguments(expression, namespace)
    )


def signature_hints(
    source: Callable[..., object],
    original: object,
    signature: inspect.Signature,
    supplied: Mapping[str, object] | None = None,
) -> dict[str, object]:
    localns = receiver_namespace(source, signature, supplied or {})
    explicit = signature_owner(source)
    if isinstance(original, partial):
        original = inspect.unwrap(partial_target(original))
    if getattr(explicit, "__signature__", None) is None:
        filtered = without_unavailable_supplied(
            original, supplied or {}, localns
        )
        if filtered is None:
            return get_type_hints(
                original, localns=localns, include_extras=True
            )
        declared = dict(
            cast(Mapping[str, object], getattr(original, "__annotations__", {}))
        )
    else:
        declared = {
            name: parameter.annotation
            for name, parameter in signature.parameters.items()
        } | {"return": signature.return_annotation}
        filtered = without_unavailable_supplied(
            original, supplied or {}, localns, annotations=declared
        )
        filtered = filtered if filtered is not None else declared

    return resolve_signature_hints(
        original,
        declared,
        supplied or {},
        localns,
        declared.keys() - filtered.keys(),
    )


def resolve_signature_hints(
    original: object,
    declared: Mapping[str, object],
    supplied: Mapping[str, object],
    localns: dict[str, type],
    missing: set[str],
) -> dict[str, object]:

    def annotations() -> None:
        """Hold the effective signature's annotations for type resolution."""

    annotations.__type_params__ = getattr(original, "__type_params__", ())
    globalns = getattr(original, "__globals__", {})
    if not missing:
        annotations.__annotations__ = dict(declared)
        return get_type_hints(
            annotations, globalns=globalns, localns=localns, include_extras=True
        )
    return resolve_signature_in_order(
        original, annotations, declared, supplied, localns
    )


def resolve_signature_in_order(
    original: object,
    annotations: FunctionType,
    declared: Mapping[str, object],
    supplied: Mapping[str, object],
    localns: Mapping[str, object],
    *,
    unresolved: Callable[[object, NameError], bool] | None = None,
) -> dict[str, object]:
    globalns = getattr(original, "__globals__", {})
    result: dict[str, object] = {}
    for name, annotation in declared.items():
        annotations.__annotations__ = {name: annotation}
        try:
            result.update(
                get_type_hints(
                    annotations,
                    globalns=globalns,
                    localns=localns,
                    include_extras=True,
                )
            )
        except NameError as error:
            if unresolved is not None and unresolved(annotation, error):
                continue
            if (
                name not in supplied
                or error.name != simple_annotation_name(annotation)
                or without_unavailable_supplied(
                    original, supplied, localns, annotations={name: annotation}
                )
                is None
            ):
                raise
    return result
