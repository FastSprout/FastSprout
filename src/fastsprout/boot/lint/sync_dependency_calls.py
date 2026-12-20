"""Check nested synchronous actions with asynchronous dependencies."""

import astroid.nodes as nodes
from astroid.bases import Instance, UnboundMethod
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.checkers.utils import only_required_for_messages
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .interface_decorators import inherited_bases, is_service, service_decorated

__all__ = ["SyncDependencyCallChecker"]


def async_provider(provider: nodes.NodeNG) -> bool:
    target = safe_infer(provider)
    while isinstance(target, UnboundMethod):
        target = target._proxied
    if isinstance(target, Instance):
        owner = target._proxied
        methods = next(
            (
                base.locals["__call__"]
                for base in (owner, *inherited_bases(owner))
                if "__call__" in base.locals
            ),
            (),
        )
        return len(methods) == 1 and isinstance(
            methods[0], nodes.AsyncFunctionDef
        )
    return isinstance(target, nodes.AsyncFunctionDef)


def async_dependency(statement: nodes.NodeNG) -> bool:
    if not (
        isinstance(statement, nodes.Assign | nodes.AnnAssign)
        and isinstance(value := statement.value, nodes.Call)
        and isinstance(marker := safe_infer(value.func), nodes.FunctionDef)
        and marker.qname() == "fastsprout.core.depends.marker.Depends"
    ):
        return False
    provider = next(
        iter(value.args),
        next(
            (item.value for item in value.keywords if item.arg == "dependency"),
            None,
        ),
    )
    return provider is not None and async_provider(provider)


def async_service_dependency(owners: tuple[nodes.ClassDef, ...]) -> bool:
    seen: set[str] = set()
    for owner in owners:
        for name, bindings in owner.locals.items():
            if name in seen:
                continue
            seen.add(name)
            if (
                len(bindings) == 1
                and isinstance(binding := bindings[0], nodes.AssignName)
                and isinstance(binding.parent, nodes.Assign | nodes.AnnAssign)
                and async_dependency(binding.parent)
            ):
                return True
    return False


def service_owner(
    caller: nodes.AsyncFunctionDef, receiver: nodes.NodeNG
) -> nodes.ClassDef | None:
    if (
        isinstance(owner := caller.parent, nodes.ClassDef)
        and caller.type == "method"
        and caller.args.args
        and isinstance(receiver, nodes.Name)
        and receiver.name == caller.args.args[0].name
    ):
        return owner
    inferred = safe_infer(receiver)
    return inferred._proxied if isinstance(inferred, Instance) else None


class SyncDependencyCallChecker(BaseChecker):
    name = "fastsprout-sync-dependency-call"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9536": (
                "Call to synchronous action %r cannot resolve a fresh async service dependency here",
                "sync-action-async-dependency",
                "Make the nested action asynchronous.",
            )
        }

    @only_required_for_messages("sync-action-async-dependency")
    def visit_call(self, node: nodes.Call) -> None:
        method = node.scope()
        if not (
            isinstance(method, nodes.AsyncFunctionDef)
            and isinstance(target := node.func, nodes.Attribute)
            and (owner := service_owner(method, target.expr)) is not None
            and is_service(owner)
        ):
            return
        owners = (owner, *inherited_bases(owner))
        methods = next(
            (
                base.locals[target.attrname]
                for base in owners
                if target.attrname in base.locals
            ),
            (),
        )
        if not any(
            isinstance(candidate, nodes.FunctionDef)
            and not isinstance(candidate, nodes.AsyncFunctionDef)
            and candidate.type == "method"
            and service_decorated(candidate)
            for candidate in methods
        ):
            return
        if async_service_dependency(owners):
            self.add_message(
                "sync-action-async-dependency",
                node=node,
                args=(target.attrname,),
            )
