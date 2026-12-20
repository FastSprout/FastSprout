"""Check discoverable group factories before module startup."""

import astroid.nodes as nodes
from astroid.bases import Instance
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.checkers.utils import only_required_for_messages
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .interface_decorators import decorator_path, is_service
from .sync_dependency_calls import (
    dependency_call,
    dependency_provider,
    provider_function,
)

__all__ = ["GroupFactoryChecker"]


class GroupFactoryChecker(BaseChecker):
    name = "fastsprout-group-factory"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9539": (
                "Group factory %r must declare %s as its return type",
                "missing-group-factory-type",
                "Declare the concrete action group return type so its actions can be discovered.",
            )
        }

    @only_required_for_messages("missing-group-factory-type")
    def visit_assign(self, node: nodes.Assign | nodes.AnnAssign) -> None:
        if not isinstance(node.parent, nodes.ClassDef) or not is_service(
            node.parent
        ):
            return
        call = dependency_call(node)
        provider = dependency_provider(call) if call is not None else None
        function = provider_function(provider) if provider is not None else None
        if function is None:
            return
        if function.returns is not None and group_annotation(function) is None:
            return
        group = missing_group_type(function)
        if group is not None:
            self.add_message(
                "missing-group-factory-type",
                node=node,
                args=(function.name, group.name),
            )

    visit_annassign = visit_assign


def missing_group_type(function: nodes.FunctionDef) -> nodes.ClassDef | None:
    annotation = group_annotation(function)
    for item in function.nodes_of_class(nodes.Return):
        if item.scope() is not function or item.value is None:
            continue
        result = safe_infer(item.value)
        if not isinstance(result, Instance) or not is_service(result._proxied):
            continue
        group = result._proxied
        if (
            not isinstance(annotation, nodes.ClassDef)
            or annotation.qname() != group.qname()
        ):
            return group
    return None


def group_annotation(function: nodes.FunctionDef) -> nodes.NodeNG | None:
    returns = function.returns
    while (
        isinstance(returns, nodes.Subscript)
        and decorator_path(returns.value)[0]
        in {("typing", "Annotated"), ("typing_extensions", "Annotated")}
        and isinstance(returns.slice, nodes.Tuple)
        and returns.slice.elts
        and isinstance(returns.slice.elts[0], nodes.NodeNG)
    ):
        returns = returns.slice.elts[0]
    if isinstance(returns, nodes.Const) and isinstance(returns.value, str):
        _, bindings = function.lookup(returns.value)
        inferred = safe_infer(bindings[0]) if len(bindings) == 1 else None
    else:
        inferred = safe_infer(returns) if returns else None
    return inferred if isinstance(inferred, nodes.NodeNG) else None
