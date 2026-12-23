"""Recognize async stream return annotations without evaluating them."""

from collections.abc import Iterator, Sequence
from typing import NamedTuple, cast

import astroid.nodes as nodes
from astroid.bases import Proxy
from astroid.builder import extract_node
from astroid.exceptions import AstroidError
from astroid.util import UninferableBase, safe_infer

__all__ = ["annotation_layers", "typed_stream"]

STREAM_TYPES = {
    f"{module}.{name}"
    for module in ("typing", "_collections_abc")
    for name in ("AsyncIterable", "AsyncIterator", "AsyncGenerator")
}

type AliasDefinition = nodes.TypeAlias | nodes.AnnAssign | nodes.Assign


class AliasScope(NamedTuple):
    """An annotation and the scope where it was supplied."""

    annotation: object
    arguments: dict[int, "AliasScope"]
    active: frozenset[int]


def shadowed(name: nodes.Name, action: nodes.FunctionDef) -> bool:
    return any(
        not isinstance(binding.parent, nodes.TypeVar)
        for binding in action.locals.get(name.name, ())
    )


def stream_annotation(action: nodes.AsyncFunctionDef) -> nodes.NodeNG | None:
    return resolve_annotation(action.returns, action)


def resolve_annotation(
    annotation: nodes.NodeNG | None, action: nodes.FunctionDef
) -> nodes.NodeNG | None:
    if isinstance(annotation, nodes.Const) and isinstance(
        annotation.value, str
    ):
        try:
            parsed = extract_node(f"({annotation.value})")
        except AstroidError:
            return None
        if not isinstance(parsed, nodes.NodeNG):
            return None
        annotation = parsed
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


def assigned_alias(binding: object) -> AliasDefinition | None:
    if not isinstance(binding, nodes.AssignName):
        return None
    alias = binding.parent
    if isinstance(alias, nodes.TypeAlias | nodes.Assign):
        return alias
    if isinstance(alias, nodes.AnnAssign) and alias.value is not None:
        declared = safe_infer(alias.annotation)
        if (
            isinstance(declared, nodes.ClassDef)
            and declared.qname() == "typing.TypeAlias"
        ):
            return alias
    return None


def imported_alias(binding: object, name: str) -> AliasDefinition | None:
    seen: set[int] = set()
    while isinstance(binding, nodes.ImportFrom):
        if id(binding) in seen:
            return None
        seen.add(id(binding))
        if (result := imported_binding(binding, name)) is None:
            return None
        name, binding = result
    return assigned_alias(binding)


def type_alias(
    name: nodes.Name | nodes.Attribute,
) -> AliasDefinition | None:
    bindings: Sequence[nodes.NodeNG | Proxy | UninferableBase]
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


def annotated_item(node: object) -> nodes.NodeNG | None:
    if not (
        isinstance(node, nodes.Subscript)
        and isinstance(node.slice, nodes.Tuple)
        and len(node.slice.elts) > 1
    ):
        return None
    declared = safe_infer(node.value)
    first: object = node.slice.elts[0]
    if (
        isinstance(declared, nodes.ClassDef | nodes.FunctionDef)
        and declared.qname() == "typing.Annotated"
        and isinstance(first, nodes.NodeNG)
    ):
        return first
    return None


def type_names(node: nodes.NodeNG) -> Iterator[nodes.Name]:
    if (item := annotated_item(node)) is not None:
        yield from type_names(item)
        return
    if isinstance(node, nodes.Name):
        yield node
        return
    for child in node.get_children():
        yield from type_names(child)


def legacy_parameter(name: nodes.Name) -> int | None:
    _, bindings = name.lookup(name.name)
    if len(bindings) != 1 or not isinstance(bindings[0], nodes.AssignName):
        return None
    binding = bindings[0]
    assignment = binding.parent
    if not isinstance(assignment, nodes.Assign) or not isinstance(
        assignment.value, nodes.Call
    ):
        return None
    declared = safe_infer(assignment.value.func)
    if (
        isinstance(declared, nodes.ClassDef)
        and declared.qname() == "typing.TypeVar"
    ):
        return id(binding)
    return None


def alias_parameters(alias: AliasDefinition) -> list[int]:
    if isinstance(alias, nodes.Assign | nodes.AnnAssign):
        return list(
            dict.fromkeys(
                parameter
                for name in type_names(cast(nodes.NodeNG, alias.value))
                if (parameter := legacy_parameter(name)) is not None
            )
        )
    if not all(isinstance(param, nodes.TypeVar) for param in alias.type_params):
        return []
    return [
        id(param.name)
        for param in alias.type_params
        if isinstance(param, nodes.TypeVar)
    ]


def alias_arguments(
    alias: AliasDefinition, scope: AliasScope
) -> dict[int, AliasScope]:
    annotation = scope.annotation
    if not isinstance(annotation, nodes.Subscript):
        return {}
    params = alias_parameters(alias)
    arguments = (
        annotation.slice.elts
        if isinstance(annotation.slice, nodes.Tuple)
        else [annotation.slice]
    )
    if len(params) != len(arguments):
        return {}
    return {
        param: AliasScope(argument, scope.arguments, scope.active)
        for param, argument in zip(params, arguments, strict=True)
    }


def type_argument(
    name: nodes.Name, arguments: dict[int, AliasScope]
) -> AliasScope | None:
    _, bindings = name.lookup(name.name)
    return arguments.get(id(bindings[0])) if len(bindings) == 1 else None


def expand_alias(alias: AliasDefinition, scope: AliasScope) -> AliasScope:
    if id(alias) in scope.active:
        return AliasScope(None, scope.arguments, scope.active)
    return AliasScope(
        alias.value,
        scope.arguments | alias_arguments(alias, scope),
        scope.active | {id(alias)},
    )


def expand_scope_alias(scope: AliasScope) -> AliasScope | None:
    annotation = scope.annotation
    name = (
        annotation.value
        if isinstance(annotation, nodes.Subscript)
        else annotation
    )
    if isinstance(name, nodes.Name) and (
        value := type_argument(name, scope.arguments)
    ):
        return value
    if isinstance(name, nodes.Name | nodes.Attribute) and (
        alias := type_alias(name)
    ):
        return expand_alias(alias, scope)
    return None


def annotation_layers(annotation: nodes.NodeNG | None) -> Iterator[nodes.Tuple]:
    if annotation is not None and isinstance(
        action := annotation.scope(), nodes.FunctionDef
    ):
        annotation = resolve_annotation(annotation, action)
    scope = AliasScope(annotation, {}, frozenset())
    while isinstance(value := scope.annotation, nodes.NodeNG | Proxy):
        if (
            (item := annotated_item(value)) is not None
            and isinstance(value, nodes.Subscript)
            and isinstance(metadata := value.slice, nodes.Tuple)
        ):
            yield metadata
            scope = scope._replace(annotation=item)
        elif (expanded := expand_scope_alias(scope)) is not None:
            scope = expanded
        else:
            return


def typed_stream(action: nodes.AsyncFunctionDef) -> bool:
    scope = AliasScope(stream_annotation(action), {}, frozenset())
    while isinstance(annotation := scope.annotation, nodes.NodeNG | Proxy):
        name = (
            annotation.value
            if isinstance(annotation, nodes.Subscript)
            else annotation
        )
        if (item := annotated_item(annotation)) is not None:
            scope = scope._replace(annotation=item)
            continue
        if (expanded := expand_scope_alias(scope)) is not None:
            scope = expanded
            continue
        declared = safe_infer(name)
        return (
            isinstance(declared, nodes.ClassDef)
            and declared.qname() in STREAM_TYPES
        )
    return False
