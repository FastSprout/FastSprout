"""Find referenced types without evaluating annotation expressions."""

import ast
import typing
from collections.abc import Callable, Iterator
from inspect import getattr_static
from types import GenericAlias, ModuleType, UnionType
from typing import get_args, get_origin

from fastsprout.core.depends.hint_shapes import type_arguments

__all__ = ["resolve_annotation"]

ALIAS_TYPES: tuple[object, ...] = (
    GenericAlias,
    UnionType,
    type(typing.List[int]),  # noqa: UP006 -- legacy aliases have a distinct type
    type(typing.Union[int, str]),  # noqa: UP007 -- preserve legacy union aliases
    type(typing.Annotated[int, 0]),
    type(typing.Callable[[int], str]),
    type(Callable[[int], str]),
)


def reference(node: ast.expr, namespace: dict[str, object]) -> object:
    if isinstance(node, ast.Name):
        return namespace.get(node.id)
    if isinstance(node, ast.Attribute):
        parent = reference(node.value, namespace)
        if type(parent) is ModuleType or issubclass(type(parent), type):
            return getattr_static(parent, node.attr, None)
    return None


def referenced_types(
    node: ast.expr, namespace: dict[str, object], seen: dict[int, object]
) -> Iterator[object]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            yield from referenced_types(
                ast.parse(node.value, mode="eval").body, namespace, seen
            )
        except SyntaxError:
            return
    elif isinstance(node, ast.Name | ast.Attribute):
        yield from typed_reference(node, namespace, seen)
    else:
        for item in reference_arguments(node, namespace):
            yield from referenced_types(item, namespace, seen)


def typed_reference(
    node: ast.expr, namespace: dict[str, object], seen: dict[int, object]
) -> Iterator[object]:
    yield from referenced_value(reference(node, namespace), namespace, seen)


def referenced_value(
    value: object, namespace: dict[str, object], seen: dict[int, object]
) -> Iterator[object]:
    if id(value) in seen:
        return
    seen[id(value)] = value
    if type(value) is typing.ForwardRef and isinstance(
        value, typing.ForwardRef
    ):
        yield from referenced_types(
            ast.Constant(value=value.__forward_arg__), namespace, seen
        )
    elif issubclass(type(value), type):
        yield value
    elif any(type(value) is kind for kind in ALIAS_TYPES):
        yield from alias_references(value, namespace, seen)
    else:
        yield from sequence_references(value, namespace, seen)


def sequence_references(
    value: object, namespace: dict[str, object], seen: dict[int, object]
) -> Iterator[object]:
    if (type(value) is list or type(value) is tuple) and isinstance(
        value, list | tuple
    ):
        for item in value:
            yield from referenced_value(item, namespace, seen)


def alias_references(
    value: object, namespace: dict[str, object], seen: dict[int, object]
) -> Iterator[object]:
    origin = get_origin(value)
    arguments = get_args(value)
    for argument in arguments[:1] if origin is typing.Annotated else arguments:
        yield from referenced_value(argument, namespace, seen)


def reference_arguments(
    node: ast.expr, namespace: dict[str, object]
) -> Iterator[ast.expr]:
    if isinstance(node, ast.Subscript):
        yield node.value
    if isinstance(node, ast.Tuple | ast.List):
        yield from node.elts
    yield from type_arguments(node, namespace)


def resolve_annotation(value: object, namespace: dict[str, object]) -> object:
    if not isinstance(value, str):
        return value
    try:
        expression = ast.parse(value, mode="eval").body
    except SyntaxError:
        return value
    references = tuple(referenced_types(expression, namespace, {}))
    if len(references) == 1:
        return references[0]
    return GenericAlias(tuple, references) if references else value
