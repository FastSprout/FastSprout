"""Detect direct action calls after a module context has closed."""

import astroid.nodes as nodes
from astroid.bases import Instance
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.checkers.utils import only_required_for_messages
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .interface_decorators import (
    decorator_path,
    inherited_bases,
    is_service,
    service_decorated,
)
from .returned_stream import assigned_value

__all__ = ["ClosedModuleChecker"]


def module_facade(
    name: nodes.Name, call: nodes.Call
) -> tuple[nodes.ClassDef, nodes.AsyncWith] | None:
    _, bindings = name.lookup(name.name)
    if not (
        len(bindings) == 1
        and isinstance(binding := bindings[0], nodes.AssignName)
        and isinstance(context := binding.parent, nodes.AsyncWith)
        and context.scope() is call.scope()
        and context.tolineno < call.fromlineno
    ):
        return None
    for expression, target in context.items:
        if not (
            target is binding
            and isinstance(expression, nodes.Call)
            and expression.args
            and isinstance(
                module := safe_infer(expression.func), nodes.ClassDef
            )
            and module.qname()
            == "fastsprout.modular.implementation.module.Module"
        ):
            continue
        facade = safe_infer(expression.args[0])
        if isinstance(facade, nodes.ClassDef):
            return facade, context
    return None


def service_type(facade: nodes.ClassDef, name: str) -> nodes.ClassDef | None:
    bindings = next(
        (
            base.locals[name]
            for base in (facade, *inherited_bases(facade))
            if name in base.locals
        ),
        (),
    )
    if not (
        len(bindings) == 1
        and isinstance(binding := bindings[0], nodes.AssignName)
    ):
        return None
    statement = binding.parent
    if isinstance(statement, nodes.AnnAssign):
        target = safe_infer(statement.annotation)
    elif isinstance(statement, nodes.Assign):
        target = safe_infer(statement.value)
    else:
        return None
    if isinstance(target, Instance):
        target = target._proxied
    return (
        target
        if isinstance(target, nodes.ClassDef) and is_service(target)
        else None
    )


def service_action(service: nodes.ClassDef, name: str) -> bool:
    bindings = next(
        (
            base.locals[name]
            for base in (service, *inherited_bases(service))
            if name in base.locals
        ),
        (),
    )
    return (
        len(bindings) == 1
        and isinstance(method := bindings[0], nodes.FunctionDef)
        and service_decorated(method)
    )


def expects_error(node: nodes.Call) -> bool:
    scope = node.scope()
    if not isinstance(scope, nodes.FunctionDef) or not scope.name.startswith(
        "test_"
    ):
        return False
    for ancestor in node.node_ancestors():
        if ancestor is scope:
            break
        if isinstance(ancestor, nodes.With) and any(
            isinstance(expression, nodes.Call)
            and decorator_path(expression.func)[0] == ("pytest", "raises")
            for expression, _ in ancestor.items
        ):
            return True
    return False


class ClosedModuleChecker(BaseChecker):
    name = "fastsprout-closed-module"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9538": (
                "Action %r is called after its module context has closed",
                "closed-module-action",
                "Call the action inside its module context.",
            )
        }

    @only_required_for_messages("closed-module-action")
    def visit_call(self, node: nodes.Call) -> None:
        action = (
            assigned_value(node.func)
            if isinstance(node.func, nodes.Name)
            else node.func
        )
        if not isinstance(action, nodes.Attribute):
            return
        group = (
            assigned_value(action.expr)
            if isinstance(action.expr, nodes.Name)
            else action.expr
        )
        if not (
            isinstance(group, nodes.Attribute)
            and isinstance(facade := group.expr, nodes.Name)
            and (context := module_facade(facade, node)) is not None
            and (service := service_type(context[0], group.attrname))
            is not None
            and service_action(service, action.attrname)
            and not expects_error(node)
        ):
            return
        self.add_message(
            "closed-module-action", node=node, args=(node.func.as_string(),)
        )
