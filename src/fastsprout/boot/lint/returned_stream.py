"""Detect direct actions returning streams with yielding dependencies."""

import astroid.nodes as nodes
from astroid.bases import BoundMethod, UnboundMethod
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.checkers.utils import only_required_for_messages
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .interface_decorators import service_decorated
from .sync_dependency_calls import dependency_provider

__all__ = ["ReturnedStreamChecker"]


def yielding_dependency(value: nodes.NodeNG | None) -> bool:
    if not isinstance(value, nodes.Call):
        return False
    marker = safe_infer(value.func)
    if not (
        isinstance(marker, nodes.FunctionDef)
        and marker.qname() == "fastsprout.core.depends.marker.Depends"
    ):
        return False
    provider = dependency_provider(value)
    target = None if provider is None else safe_infer(provider)
    return isinstance(target, nodes.FunctionDef) and target.is_generator()


def returns_generator(action: nodes.AsyncFunctionDef) -> bool:
    returns = [
        item
        for item in action.nodes_of_class(nodes.Return)
        if item.scope() is action
    ]
    if len(returns) != 1 or not isinstance(returns[0].value, nodes.Call):
        return False
    source = safe_infer(returns[0].value.func)
    return isinstance(source, nodes.AsyncFunctionDef) and source.is_generator()


def resolves_yield(
    action: nodes.AsyncFunctionDef, call: nodes.Call, *, bound: bool
) -> bool:
    if any(isinstance(arg, nodes.Starred) for arg in call.args) or any(
        keyword.arg is None for keyword in call.keywords
    ):
        return False
    arguments = [*(action.args.posonlyargs or ()), *(action.args.args or ())]
    defaults = action.args.defaults or ()
    offset = len(arguments) - len(defaults)
    provided = {keyword.arg for keyword in call.keywords}
    return any(
        index >= len(call.args) + bound
        and argument.name not in provided
        and yielding_dependency(default)
        for index, (argument, default) in enumerate(
            zip(arguments[offset:], defaults, strict=True), start=offset
        )
    ) or any(
        argument.name not in provided and yielding_dependency(default)
        for argument, default in zip(
            action.args.kwonlyargs or (),
            action.args.kw_defaults or (),
            strict=True,
        )
    )


class ReturnedStreamChecker(BaseChecker):
    name = "fastsprout-returned-stream"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9537": (
                "Direct action %r returns a stream after resolving a yield dependency",
                "unmanaged-yield-stream",
                "Use a generator action so the dependency stays open while consuming the stream.",
            )
        }

    @only_required_for_messages("unmanaged-yield-stream")
    def visit_call(self, node: nodes.Call) -> None:
        target = safe_infer(node.func)
        bound = isinstance(target, BoundMethod)
        while isinstance(target, UnboundMethod):
            target = target._proxied
        if (
            isinstance(target, nodes.AsyncFunctionDef)
            and service_decorated(target)
            and not target.is_generator()
            and returns_generator(target)
            and resolves_yield(target, node, bound=bound)
        ):
            self.add_message(
                "unmanaged-yield-stream", node=node, args=(target.name,)
            )
