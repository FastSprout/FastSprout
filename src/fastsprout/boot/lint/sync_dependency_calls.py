"""Check nested synchronous actions with asynchronous dependencies."""

import astroid.nodes as nodes
from astroid.bases import Instance, UnboundMethod
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.checkers.utils import only_required_for_messages
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .interface_decorators import inherited_bases, is_service, service_decorated

__all__ = [
    "SyncDependencyCallChecker",
    "dependency_call",
    "dependency_provider",
    "is_dependency_marker",
    "provider_function",
]


def provider_function(provider: nodes.NodeNG) -> nodes.FunctionDef | None:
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
        target = methods[0] if len(methods) == 1 else None
    return target if isinstance(target, nodes.FunctionDef) else None


def async_provider(provider: nodes.NodeNG) -> bool:
    return isinstance(provider_function(provider), nodes.AsyncFunctionDef)


def is_dependency_marker(value: nodes.NodeNG) -> bool:
    marker = safe_infer(value)
    if isinstance(marker, nodes.FunctionDef):
        return marker.qname() == "fastsprout.core.depends.marker.Depends"
    return isinstance(marker, nodes.ClassDef) and any(
        base.qname() == "fastsprout.core.depends.marker.FastSproutDepends"
        for base in (marker, *inherited_bases(marker))
    )


def dependency_call(statement: nodes.NodeNG) -> nodes.Call | None:
    if not (
        isinstance(statement, nodes.Assign | nodes.AnnAssign)
        and isinstance(value := statement.value, nodes.Call)
        and is_dependency_marker(value.func)
    ):
        return None
    return value


def dependency_provider(value: nodes.Call) -> nodes.NodeNG | None:
    return next(
        iter(value.args),
        next(
            (item.value for item in value.keywords if item.arg == "dependency"),
            None,
        ),
    )


def async_dependency(statement: nodes.NodeNG) -> bool:
    value = dependency_call(statement)
    if value is None:
        return False
    provider = dependency_provider(value)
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
    if isinstance(receiver, nodes.Attribute):
        container = service_owner(caller, receiver.expr)
        if container is not None:
            target = dependency_field_owner(container, receiver.attrname)
            if target is not None:
                return target
    inferred = safe_infer(receiver)
    return inferred._proxied if isinstance(inferred, Instance) else None


def dependency_field_owner(
    owner: nodes.ClassDef, name: str
) -> nodes.ClassDef | None:
    bindings = next(
        (
            base.locals[name]
            for base in (owner, *inherited_bases(owner))
            if name in base.locals
        ),
        (),
    )
    if not (
        len(bindings) == 1
        and isinstance(binding := bindings[0], nodes.AssignName)
        and isinstance(
            statement := binding.parent, nodes.Assign | nodes.AnnAssign
        )
        and (value := dependency_call(statement)) is not None
    ):
        return None
    provider = dependency_provider(value)
    if provider is None or (
        isinstance(provider, nodes.Const) and provider.value is None
    ):
        if not isinstance(statement, nodes.AnnAssign):
            return None
        provider = statement.annotation
        if (
            isinstance(provider, nodes.Const)
            and isinstance(provider.value, str)
            and provider.value.isidentifier()
        ):
            provider = nodes.Name(
                provider.value,
                provider.lineno or 0,
                provider.col_offset or 0,
                statement,
                end_lineno=provider.end_lineno,
                end_col_offset=provider.end_col_offset,
            )
    target = safe_infer(provider)
    return target if isinstance(target, nodes.ClassDef) else None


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
