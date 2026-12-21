"""Recognize annotation forms and the namespace of bound receivers."""

import ast
import builtins
import inspect
import keyword
import sys
import typing
from collections.abc import Callable, Mapping
from functools import partial
from types import ModuleType, UnionType
from typing import cast, get_args, get_origin

__all__ = [
    "annotated_parts",
    "missing_type_member",
    "optional_hint",
    "receiver_namespace",
    "signature_owner",
    "simple_annotation_name",
    "type_arguments",
    "without_unavailable_supplied",
]


def without_unavailable_supplied(
    target: object,
    supplied: Mapping[str, object],
    localns: Mapping[str, object],
    *,
    annotations: Mapping[str, object] | None = None,
) -> dict[str, object] | None:
    if not supplied or (
        annotations is None and getattr(target, "__no_type_check__", False)
    ):
        return None
    if annotations is None:
        annotations = cast(
            Mapping[str, object], getattr(target, "__annotations__", {}) or {}
        )
    globalns = getattr(target, "__globals__", {})
    builtins_namespace = annotation_builtins(globalns)
    if builtins_namespace is None:
        return None
    type_parameters = {
        getattr(parameter, "__name__", None)
        for parameter in getattr(target, "__type_params__", ())
    }
    unavailable = {
        name
        for name, annotation in annotations.items()
        if name in supplied
        and (identifier := simple_annotation_name(annotation)) is not None
        and identifier not in globalns
        and identifier not in localns
        and identifier not in builtins_namespace
        and identifier not in type_parameters
    }
    if not unavailable:
        return None
    return {
        name: value
        for name, value in annotations.items()
        if name not in unavailable
    }


def annotation_builtins(
    globalns: Mapping[str, object],
) -> Mapping[str, object] | None:
    namespace = (
        vars(builtins)
        if sys.version_info >= (3, 14)  # pragma: no cover
        else globalns.get("__builtins__", builtins)
    )
    if isinstance(namespace, ModuleType):
        return vars(namespace)
    return namespace if isinstance(namespace, dict) else None


def forward_ref_text(annotation: object) -> object:
    if (
        isinstance(annotation, typing.ForwardRef)
        and annotation.__forward_module__ is None
    ):
        return annotation.__forward_arg__
    return annotation


def simple_annotation_name(annotation: object) -> str | None:
    annotation = forward_ref_text(annotation)
    if not isinstance(annotation, str):
        return None
    if annotation.startswith(("'", '"')):
        try:
            annotation = ast.literal_eval(annotation)
        except (SyntaxError, ValueError):
            return None
    if (
        isinstance(annotation, str)
        and annotation.isidentifier()
        and not keyword.iskeyword(annotation)
    ):
        return annotation
    return None


def receiver_namespace(
    function: Callable[..., object],
    signature: inspect.Signature,
    supplied: Mapping[str, object],
) -> dict[str, type]:
    globalns = getattr(inspect.unwrap(function), "__globals__", {})
    receiver = (
        function.__self__
        if inspect.ismethod(function)
        else getattr(function, "binding_owner", None)
    )
    if receiver is not None:
        owner = receiver if isinstance(receiver, type) else type(receiver)
        return {
            base.__name__: base
            for base in owner.__mro__
            if base.__module__ != "builtins" and base.__name__ not in globalns
        }
    parameter = next(iter(signature.parameters.values()), None)
    if (
        parameter is None
        or parameter.name not in supplied
        or not isinstance(parameter.annotation, str)
    ):
        return {}
    return {
        base.__name__: base
        for base in type(supplied[parameter.name]).__mro__
        if parameter.annotation == base.__name__
        and base.__name__ not in globalns
    }


def signature_owner(source: Callable[..., object]) -> Callable[..., object]:
    explicit = source
    while True:
        explicit = inspect.unwrap(
            explicit,
            stop=lambda item: getattr(item, "__signature__", None) is not None,
        )
        if (
            not isinstance(explicit, partial)
            or getattr(explicit, "__signature__", None) is not None
        ):
            return explicit
        explicit = explicit.func


def annotated_parts(
    annotation: object, namespace: dict[str, object]
) -> tuple[ast.expr, list[ast.expr]] | None:
    if not isinstance(annotation, str):
        return None
    match ast.parse(annotation, mode="eval").body:
        case ast.Constant(value=str(source)):
            return annotated_parts(source, namespace)
        case ast.Subscript(
            value=form, slice=ast.Tuple(elts=[value, *metadata])
        ) if metadata and typing_form(form, namespace) is typing.Annotated:
            return value, metadata
        case _:
            return None


def optional_hint(annotation: object, namespace: dict[str, object]) -> bool:
    if not isinstance(annotation, str):
        return get_origin(annotation) in (
            typing.Union,
            UnionType,
        ) and type(None) in get_args(annotation)

    expression = ast.parse(annotation, mode="eval").body
    match expression:
        case ast.Constant(value=str(source)):
            return optional_hint(source, namespace)
        case (
            ast.BinOp(left=ast.Constant(value=None), op=ast.BitOr())
            | ast.BinOp(op=ast.BitOr(), right=ast.Constant(value=None))
        ):
            return True
        case ast.Subscript():
            return optional_typing_form(expression, namespace)
        case _:
            return False


def typing_form(expression: ast.expr, namespace: dict[str, object]) -> object:
    match expression:
        case ast.Name(id=name):
            return namespace.get(name)
        case ast.Attribute(value=ast.Name(id=module), attr=name) if (
            namespace.get(module) is typing
        ):
            return vars(typing).get(name)
        case _:
            return None


def union_has_none(expression: ast.expr) -> bool:
    return isinstance(expression, ast.Tuple) and any(
        isinstance(member, ast.Constant) and member.value is None
        for member in expression.elts
    )


def optional_typing_form(
    expression: ast.Subscript, namespace: dict[str, object]
) -> bool:
    form = typing_form(expression.value, namespace)
    if form is typing.Optional:
        return not isinstance(expression.slice, ast.Tuple)
    return form is typing.Union and union_has_none(expression.slice)


def missing_type_member(
    annotation: object, namespace: dict[str, object], error: AttributeError
) -> bool:
    if isinstance(annotation, typing.ForwardRef):
        annotation = annotation.__forward_arg__
    if isinstance(annotation, str):
        return missing_qualified_reference(
            ast.parse(annotation, mode="eval").body, namespace, error
        )
    origin = get_origin(annotation)
    if origin is typing.Literal:
        return False
    args = get_args(annotation)
    return any(
        missing_type_member(part, namespace, error)
        for part in (args[:1] if origin is typing.Annotated else args)
    )


def missing_qualified_reference(
    expression: ast.expr, namespace: dict[str, object], error: AttributeError
) -> bool:
    match expression:
        case ast.Attribute(value=owner, attr=name) if name == error.name:
            return missing_static_member(owner, name, namespace, error.obj)
        case ast.Constant(value=str(source)):
            return missing_type_member(source, namespace, error)
        case _:
            return any(
                missing_qualified_reference(part, namespace, error)
                for part in type_arguments(expression, namespace)
            )


def type_arguments(
    expression: ast.expr, namespace: dict[str, object]
) -> tuple[ast.expr, ...]:
    match expression:
        case ast.BinOp(left=left, op=ast.BitOr(), right=right):
            return left, right
        case ast.IfExp(body=body, orelse=alternative):
            return body, alternative
        case ast.Subscript(value=form, slice=argument):
            return subscript_arguments(argument, typing_form(form, namespace))
        case _:
            return ()


def subscript_arguments(
    expression: ast.expr, form: object
) -> tuple[ast.expr, ...]:
    if form is typing.Literal:
        return ()
    arguments = (
        tuple(expression.elts)
        if isinstance(expression, ast.Tuple)
        else (expression,)
    )
    return arguments[:1] if form is typing.Annotated else arguments


def missing_static_member(
    owner: ast.expr,
    name: str,
    namespace: dict[str, object],
    reported_owner: object,
) -> bool:
    missing = inspect.Parameter.empty
    return (
        isinstance(owner, ast.Name)
        and (target := namespace.get(owner.id, missing)) is not missing
        and target is reported_owner
        and inspect.getattr_static(target, name, missing) is missing
    )
