"""Recognize async stream return annotations without evaluating them."""

from typing import Annotated

import astroid.nodes as nodes
from astroid.builder import extract_node
from astroid.exceptions import AstroidError
from astroid.util import safe_infer

__all__ = ["typed_stream"]

STREAM_TYPES = {
    f"{module}.{name}"
    for module in ("typing", "_collections_abc")
    for name in ("AsyncIterable", "AsyncIterator", "AsyncGenerator")
}


def shadowed(name: nodes.Name, action: nodes.AsyncFunctionDef) -> bool:
    return any(
        not isinstance(binding.parent, nodes.TypeVar)
        for binding in action.locals.get(name.name, ())
    )


def stream_annotation(action: nodes.AsyncFunctionDef) -> nodes.NodeNG | None:
    annotation = action.returns
    if isinstance(annotation, nodes.Const) and isinstance(
        annotation.value, str
    ):
        try:
            annotation = extract_node(f"({annotation.value})")
        except AstroidError:
            return None
        if not isinstance(annotation, nodes.NodeNG):
            return None
        annotation.parent = action
    if annotation is not None and any(
        shadowed(name, action) for name in annotation.nodes_of_class(nodes.Name)
    ):
        return None
    return annotation


def type_alias(name: nodes.Name) -> nodes.TypeAlias | None:
    _, bindings = name.lookup(name.name)
    if not bindings:
        bindings = name.scope().locals.get(name.name, [])
    if (
        len(bindings) == 1
        and isinstance(binding := bindings[0], nodes.AssignName)
        and isinstance(alias := binding.parent, nodes.TypeAlias)
    ):
        return alias
    return None


def typed_stream(action: nodes.AsyncFunctionDef) -> bool:
    annotation = stream_annotation(action)
    seen: set[int] = set()
    while annotation is not None:
        name = (
            annotation.value
            if isinstance(annotation, nodes.Subscript)
            else annotation
        )
        if isinstance(name, nodes.Name) and (alias := type_alias(name)):
            if id(alias) in seen:
                return False
            seen.add(id(alias))
            annotation = alias.value
            continue
        declared = safe_infer(name)
        if (
            isinstance(annotation, nodes.Subscript)
            and isinstance(annotation.slice, nodes.Tuple)
            and len(annotation.slice.elts) > 1
            and isinstance(declared, nodes.ClassDef | nodes.FunctionDef)
            and declared.qname()
            == f"{Annotated.__module__}.{Annotated.__qualname__}"
        ):
            annotation = annotation.slice.elts[0]
            continue
        return (
            isinstance(declared, nodes.ClassDef)
            and declared.qname() in STREAM_TYPES
        )
    return False
