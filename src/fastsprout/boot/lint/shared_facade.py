"""Recognize class-shared capabilities without executing facade code."""

from typing import Protocol

import astroid.nodes as nodes
from astroid.exceptions import AstroidError
from astroid.util import safe_infer

from .interface_decorators import (
    ACTION_BASE,
    decorator_path,
    inherited_bases,
    is_service,
    service_decorator,
)

__all__ = ["class_capability", "constructed_capability"]


def known_metaclass(target: nodes.ClassDef) -> bool:
    try:
        meta = target.metaclass()
    except AstroidError:
        return False
    if meta is None:
        return not any(
            keyword.arg == "metaclass" for keyword in target.keywords
        )
    return isinstance(meta, nodes.ClassDef) and meta.qname() == (
        f"{type(Protocol).__module__}.{type(Protocol).__qualname__}"
    )


def constructed_capability(value: nodes.NodeNG | None) -> bool:
    if not (
        isinstance(value, nodes.Call)
        and isinstance(target := safe_infer(value.func), nodes.ClassDef)
    ):
        return False
    if target.decorators and any(
        not service_decorator(*decorator_path(decorator))
        for decorator in target.decorators.nodes
    ):
        return False
    bases = (target, *inherited_bases(target))
    if not known_metaclass(target):
        return False
    if any(
        "__get__" in base.locals
        or ("__new__" in base.locals and base.qname() != "builtins.object")
        for base in bases
    ):
        return False
    return is_service(target) or any(
        base.qname() == ACTION_BASE for base in bases
    )


def dynamic_attributes(owner: nodes.ClassDef) -> bool:
    if owner.qname() == "builtins.object":
        return False
    if "__getattribute__" in owner.locals:
        return True
    return any(
        dynamic_call(call) for call in owner.nodes_of_class(nodes.Call)
    ) or any(
        isinstance(node.value, nodes.Attribute)
        and node.value.attrname == "__dict__"
        for node in owner.nodes_of_class(nodes.Subscript)
    )


def dynamic_call(call: nodes.Call) -> bool:
    if uses_receiver(call):
        return True
    if isinstance(call.func, nodes.Name) and call.func.name == "super":
        return True
    if (
        isinstance(call.func, nodes.Attribute)
        and call.func.attrname == "__setattr__"
    ):
        return True
    target = safe_infer(call.func)
    return isinstance(target, nodes.FunctionDef) and target.qname() in {
        "builtins.setattr",
        "builtins.vars",
    }


def uses_receiver(call: nodes.Call) -> bool:
    scope = call.scope()
    if not isinstance(scope, nodes.FunctionDef) or not isinstance(
        scope.parent, nodes.ClassDef
    ):
        return False
    arguments = [*(scope.args.posonlyargs or ()), *(scope.args.args or ())]
    if not arguments:
        return False
    receiver = arguments[0].name
    values = [*call.args, *(keyword.value for keyword in call.keywords)]
    return (
        any(keyword.arg is None for keyword in call.keywords)
        or any(
            isinstance(value, nodes.Starred)
            or (isinstance(value, nodes.Name) and value.name == receiver)
            for value in values
        )
        or (
            isinstance(call.func, nodes.Attribute)
            and isinstance(call.func.expr, nodes.Name)
            and call.func.expr.name == receiver
        )
    )


def class_capability(facade: nodes.ClassDef, name: str) -> bool:
    owners = (facade, *inherited_bases(facade))
    if not known_metaclass(facade) or any(
        name in owner.instance_attrs or dynamic_attributes(owner)
        for owner in owners
    ):
        return False
    definitions = next(
        (owner.locals[name] for owner in owners if name in owner.locals), ()
    )
    if len(definitions) != 1 or not isinstance(
        binding := definitions[0], nodes.AssignName
    ):
        return False
    assignment = binding.parent
    return isinstance(assignment, nodes.Assign | nodes.AnnAssign) and (
        constructed_capability(assignment.value)
    )
