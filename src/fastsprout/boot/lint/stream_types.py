"""Recognize async stream return annotations without evaluating them."""

from typing import Annotated

import astroid.nodes as nodes
from astroid.bases import Proxy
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


def imported_binding(
    binding: nodes.ImportFrom, name: str
) -> tuple[str, object] | None:
    try:
        name = binding.real_name(name)
        module = binding.do_import_module()
    except AstroidError:
        return None
    bindings = module.locals.get(name, [])
    return (name, bindings[0]) if len(bindings) == 1 else None


def imported_alias(binding: object, name: str) -> nodes.TypeAlias | None:
    seen: set[int] = set()
    while isinstance(binding, nodes.ImportFrom):
        if id(binding) in seen:
            return None
        seen.add(id(binding))
        if (result := imported_binding(binding, name)) is None:
            return None
        name, binding = result
    if isinstance(binding, nodes.AssignName) and isinstance(
        alias := binding.parent, nodes.TypeAlias
    ):
        return alias
    return None


def type_alias(name: nodes.Name | nodes.Attribute) -> nodes.TypeAlias | None:
    if isinstance(name, nodes.Name):
        local_name = name.name
        _, bindings = name.lookup(local_name)
        if not bindings:
            bindings = name.scope().locals.get(local_name, [])
    else:
        local_name = name.attrname
        module = safe_infer(name.expr)
        if not isinstance(module, nodes.Module):
            return None
        bindings = module.locals.get(local_name, [])
    return (
        imported_alias(bindings[0], local_name) if len(bindings) == 1 else None
    )


def alias_arguments(
    alias: nodes.TypeAlias, annotation: object
) -> dict[int, object]:
    params = alias.type_params
    if not params:
        return {}
    if not isinstance(annotation, nodes.Subscript):
        return {}
    arguments = (
        annotation.slice.elts
        if isinstance(annotation.slice, nodes.Tuple)
        else [annotation.slice]
    )
    if len(params) != len(arguments) or not all(
        isinstance(param, nodes.TypeVar) for param in params
    ):
        return {}
    return {
        id(param.name): argument
        for param, argument in zip(params, arguments, strict=True)
        if isinstance(param, nodes.TypeVar)
    }


def type_argument(
    name: nodes.Name, arguments: dict[int, object]
) -> object | None:
    _, bindings = name.lookup(name.name)
    return arguments.get(id(bindings[0])) if len(bindings) == 1 else None


def expand_alias(
    alias: nodes.TypeAlias,
    annotation: object,
    arguments: dict[int, object],
    seen: set[int],
) -> object | None:
    if id(alias) in seen:
        return None
    seen.add(id(alias))
    arguments.update(alias_arguments(alias, annotation))
    return alias.value


def typed_stream(action: nodes.AsyncFunctionDef) -> bool:
    annotation: object = stream_annotation(action)
    seen: set[int] = set()
    arguments: dict[int, object] = {}
    while isinstance(annotation, nodes.NodeNG | Proxy):
        name = (
            annotation.value
            if isinstance(annotation, nodes.Subscript)
            else annotation
        )
        if isinstance(name, nodes.Name) and (
            value := type_argument(name, arguments)
        ):
            annotation = value
            continue
        if isinstance(name, nodes.Name | nodes.Attribute) and (
            alias := type_alias(name)
        ):
            annotation = expand_alias(alias, annotation, arguments, seen)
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
