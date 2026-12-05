"""Recognize annotation forms without evaluating unresolved type names."""

import ast
import inspect
import typing
from types import UnionType
from typing import get_args, get_origin

__all__ = ["annotated_parts", "missing_type_member", "optional_hint"]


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
