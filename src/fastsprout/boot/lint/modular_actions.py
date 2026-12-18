"""Infer native action ownership from facade declarations."""

from collections.abc import Iterable
from functools import partial
from typing import NamedTuple

import astroid.nodes as nodes
from astroid.bases import Instance
from astroid.exceptions import (
    AstroidError,
    AttributeInferenceError,
    InferenceError,
    MroError,
)
from astroid.objects import Property
from astroid.util import safe_infer

from fastsprout.actions import Action

__all__ = [
    "ReexportSource",
    "action_decorated",
    "dependency_facade",
    "facade_reexport",
    "interface_decorated",
    "is_facade_class",
    "reexport_source",
    "stored_dependency",
]

ACTION_CLASS = f"{Action.__module__}.{Action.__qualname__}"
SERVICE_CLASS = "fastsprout.actions.service.simple_service.Service"


def is_facade_class(owner: nodes.ClassDef, facades: set[str]) -> bool:
    try:
        return owner.qname() in facades or any(
            base.qname() == "fastsprout.modular.implementation.facade.Facade"
            for base in owner.ancestors()
        )
    except AstroidError:
        return False


class ReexportSource(NamedTuple):
    receiver: nodes.NodeNG
    member: str
    expression: nodes.NodeNG


def imported_symbol(node: nodes.NodeNG, module: str, symbol: str) -> bool:
    if isinstance(node, nodes.Attribute):
        return (
            node.attrname == symbol
            and isinstance(source := safe_infer(node.expr), nodes.Module)
            and source.name == module
        )
    if not isinstance(node, nodes.Name):
        return False
    _, bindings = node.lookup(node.name)
    return (
        len(bindings) == 1
        and isinstance(binding := bindings[0], nodes.ImportFrom)
        and binding.modname == module
        and any(
            original == symbol and (alias or original) == node.name
            for original, alias in binding.names
        )
    )


def literal_getattr(call: nodes.Call) -> str | None:
    if len(call.args) not in (2, 3) or call.keywords:
        return None
    name = call.args[1]
    if not isinstance(name, nodes.Const) or not isinstance(name.value, str):
        return None
    function = safe_infer(call.func)
    if (
        isinstance(function, nodes.FunctionDef)
        and function.qname() == "builtins.getattr"
    ):
        return name.value
    return None


def reexport_source(value: nodes.NodeNG | None) -> ReexportSource | None:
    while (
        isinstance(value, nodes.Call)
        and value.args
        and imported_symbol(value.func, partial.__module__, partial.__name__)
    ):
        value = value.args[0]
    if isinstance(value, nodes.Attribute):
        return ReexportSource(value.expr, value.attrname, value)
    if (
        isinstance(value, nodes.Call)
        and (name := literal_getattr(value)) is not None
    ):
        return ReexportSource(value.args[0], name, value)
    return None


def assigned_value(name: nodes.NodeNG) -> nodes.NodeNG | None:
    if not isinstance(name, nodes.Name):
        return None
    _, assignments = name.lookup(name.name)
    if (
        len(assignments) != 1
        or not isinstance(assignments[0], nodes.AssignName)
        or not isinstance(assignments[0].parent, nodes.Assign | nodes.AnnAssign)
    ):
        return None
    return assignments[0].parent.value


def action_symbol(name: nodes.NodeNG) -> bool:
    current: nodes.NodeNG | None = name
    seen: set[nodes.NodeNG] = set()
    while current is not None and current not in seen:
        seen.add(current)
        if imported_symbol(current, "fastsprout.actions", "action"):
            return True
        current = assigned_value(current)
    return False


def action_decorated(definition: nodes.ClassDef | nodes.FunctionDef) -> bool:
    decorators = definition.decorators
    if decorators is None:
        return False
    return any(
        action_symbol(
            decorator.func if isinstance(decorator, nodes.Call) else decorator
        )
        for decorator in decorators.nodes
    )


def interface_import(target: nodes.NodeNG) -> bool:
    if not isinstance(target, nodes.Name):
        return False
    _, names = target.lookup(target.name)
    return any(
        isinstance(binding, nodes.ImportFrom)
        and (parts := (binding.modname or "").split("."))[:2]
        == ["fastsprout", "interfaces"]
        and len(parts) == 3
        and any(
            original == parts[-1] and (alias or original) == target.name
            for original, alias in binding.names
        )
        for binding in names
    )


def interface_decorated(
    definition: nodes.ClassDef | nodes.FunctionDef,
) -> bool:
    if definition.decorators is None:
        return False
    for decorator in definition.decorators.nodes:
        target = (
            decorator.func if isinstance(decorator, nodes.Call) else decorator
        )
        while isinstance(target, nodes.Attribute):
            target = target.expr
        if (
            imported_symbol(target, "fastsprout.interfaces.rest", "rest")
            or imported_symbol(target, "fastsprout.interfaces", "rest")
            or imported_symbol(target, "fastsprout.interfaces.common", "all_in")
            or interface_import(target)
        ):
            return True
    return False


def group_has_action(group: nodes.ClassDef, member: str) -> bool:
    if member.startswith("_"):
        return False
    try:
        hierarchy = group.mro()
    except MroError:
        return False
    for owner in hierarchy:
        if methods := owner.locals.get(member):
            return all(group_method(method) for method in methods)
    return False


def group_method(node: object) -> bool:
    method = safe_infer(node) if isinstance(node, nodes.AssignName) else node
    return (
        isinstance(method, nodes.AsyncFunctionDef)
        and method.type in {"function", "method"}
        and (method.decorators is None or action_decorated(method))
    )


def reexport_message(value: object, member: str | None) -> str | None:
    if (
        member is None
        and isinstance(value, nodes.FunctionDef)
        and action_decorated(value)
    ):
        return "foreign-module-action"
    if not isinstance(value, Instance) or not isinstance(
        action_type := value._proxied, nodes.ClassDef
    ):
        return None
    bases = {base.qname() for base in action_type.ancestors()}
    if (
        action_decorated(action_type)
        or SERVICE_CLASS == action_type.qname()
        or SERVICE_CLASS in bases
    ):
        if member is None:
            return "foreign-module-action-group"
        return (
            "foreign-module-action"
            if group_has_action(action_type, member)
            else None
        )
    return (
        "foreign-module-action"
        if member is None and ACTION_CLASS in bases
        else None
    )


def dependency_facade(
    method: nodes.FunctionDef, receiver: nodes.Name
) -> nodes.ClassDef | None:
    index, argument = method.args.find_argname(receiver.name)
    if argument is None or index is None:
        return None
    args = method.args
    annotations = [
        *args.posonlyargs_annotations,
        *args.annotations,
        *args.kwonlyargs_annotations,
    ]
    annotation = annotations[index] if index < len(annotations) else None
    candidate = safe_infer(annotation) if annotation is not None else None
    return candidate if isinstance(candidate, nodes.ClassDef) else None


def stored_dependency(
    owner: nodes.ClassDef, receiver: nodes.NodeNG
) -> nodes.ClassDef | None:
    if not (
        isinstance(receiver, nodes.Attribute)
        and isinstance(receiver.expr, nodes.Name)
        and receiver.expr.name == "self"
    ):
        return None
    try:
        assignments = owner.instance_attr(receiver.attrname)
    except AttributeInferenceError:
        return None
    if len(assignments) != 1:
        return None
    binding = assignments[0]
    method = binding.scope()
    if (
        isinstance(method, nodes.FunctionDef)
        and method.name == "__init__"
        and (receiver.scope() is not method or binding.lineno < receiver.lineno)
        and isinstance(binding.parent, nodes.Assign | nodes.AnnAssign)
        and isinstance(value := binding.parent.value, nodes.Name)
    ):
        return dependency_facade(method, value)
    return None


def field_values(value: object) -> Iterable[object]:
    if not isinstance(value, Property):
        return (value,)
    getter: nodes.FunctionDef | nodes.Lambda = value.function
    try:
        return tuple(getter.infer_call_result(None))
    except InferenceError:
        return (None,)


def facade_reexport(
    facade: nodes.ClassDef, name: str, member: str | None = None
) -> str | None:
    for lookup in (facade.instance_attr, facade.getattr):
        try:
            fields = lookup(name)
        except AttributeInferenceError:
            continue
        messages = {
            reexport_message(value, member)
            for field in fields
            for value in field_values(safe_infer(field))
        }
        return messages.pop() if len(messages) == 1 else None
    return None
