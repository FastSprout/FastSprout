"""Detect direct actions returning streams with yielding dependencies."""

import astroid.nodes as nodes
from astroid import Uninferable
from astroid.bases import BoundMethod, UnboundMethod
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.checkers.utils import only_required_for_messages
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .dependency_resources import (
    known_generator,
    parameter_yields,
    yielding_dependency,
)
from .interface_decorators import (
    decorator_path,
    imported_symbol,
    inherited_bases,
    is_service,
    service_decorated,
    service_decorator,
)
from .stream_types import typed_stream

__all__ = ["ReturnedStreamChecker", "assigned_value"]


def decorator_has_yield(action: nodes.AsyncFunctionDef) -> bool:
    for decorator in action.decorators.nodes if action.decorators else ():
        path, _ = decorator_path(decorator)
        if not (
            isinstance(decorator, nodes.Call)
            and path[:2] == ("fastsprout", "actions")
            and path[-1] == "action"
        ):
            continue
        for keyword in decorator.keywords:
            if (
                keyword.arg == "dependencies"
                and isinstance(keyword.value, nodes.List | nodes.Tuple)
                and any(
                    yielding_dependency(item)
                    for item in keyword.value.elts
                    if isinstance(item, nodes.NodeNG)
                )
            ):
                return True
    return False


def returns_generator(action: nodes.AsyncFunctionDef) -> bool:
    returns = [
        item
        for item in action.nodes_of_class(nodes.Return)
        if item.scope() is action
    ]
    for result in returns:
        value = (
            assigned_value(result.value)
            if isinstance(result.value, nodes.Name)
            else result.value
        )
        if not isinstance(value, nodes.Call):
            return False
        source = safe_infer(value.func)
        while isinstance(source, UnboundMethod):
            source = source._proxied
        if not isinstance(
            source, nodes.AsyncFunctionDef
        ) or not known_generator(source, action=True):
            return False
    return bool(returns)


def resolves_yield(
    action: nodes.AsyncFunctionDef,
    call: nodes.Call,
    bound: bool,
    partials: list[nodes.Call],
) -> bool:
    args = [*call.args, *(arg for part in partials for arg in part.args[1:])]
    keywords = [
        *call.keywords,
        *(key for part in partials for key in part.keywords),
    ]
    if any(isinstance(arg, nodes.Starred) for arg in args) or any(
        keyword.arg is None for keyword in keywords
    ):
        return False
    arguments = [*(action.args.posonlyargs or ()), *(action.args.args or ())]
    annotations = [
        *(action.args.posonlyargs_annotations or ()),
        *(action.args.annotations or ()),
    ]
    defaults = action.args.defaults or ()
    offset = len(arguments) - len(defaults)
    provided = {keyword.arg for keyword in keywords}
    return any(
        index >= len(args) + bound
        and argument.name not in provided
        and parameter_yields(default, annotation)
        for index, (argument, default, annotation) in enumerate(
            zip(
                arguments,
                [*([None] * offset), *defaults],
                annotations,
                strict=True,
            )
        )
    ) or any(
        argument.name not in provided and parameter_yields(default, annotation)
        for argument, default, annotation in zip(
            action.args.kwonlyargs or (),
            action.args.kw_defaults or (),
            action.args.kwonlyargs_annotations or (),
            strict=True,
        )
    )


def assigned_value(name: nodes.Name) -> nodes.NodeNG | None:
    _, bindings = name.lookup(name.name)
    if (
        len(bindings) == 1
        and isinstance(binding := bindings[0], nodes.AssignName)
        and isinstance(
            statement := binding.parent, nodes.Assign | nodes.AnnAssign
        )
    ):
        return statement.value
    return None


def fresh_service(call: nodes.Call) -> nodes.ClassDef | None:
    action, _ = partial_target(call.func)
    if isinstance(action, nodes.Name):
        action = assigned_value(action)
    receiver: nodes.NodeNG | None = (
        action.expr if isinstance(action, nodes.Attribute) else None
    )
    if isinstance(receiver, nodes.Name):
        receiver = assigned_value(receiver)
    if not (
        isinstance(receiver, nodes.Call)
        and isinstance(owner := safe_infer(receiver.func), nodes.ClassDef)
        and is_service(owner)
        and owner.metaclass() is None
    ):
        return None
    bases = (owner, *inherited_bases(owner))
    if any(
        ("__new__" in base.locals or "__init__" in base.locals)
        and base.qname() != "builtins.object"
        for base in bases
    ):
        return None
    return owner


def final_service(call: nodes.Call) -> nodes.ClassDef | None:
    action = partial_target(call.func)[0]
    if not isinstance(scope := call.scope(), nodes.FunctionDef):
        return None
    owner = scope.parent
    if not (
        isinstance(owner, nodes.ClassDef)
        and is_service(owner)
        and (args := scope.args.posonlyargs or scope.args.args)
        and isinstance(action, nodes.Attribute)
        and isinstance(receiver := action.expr, nodes.Name)
        and receiver.lookup(receiver.name)[1] == [args[0]]
        and owner.decorators
        and any(
            isinstance(decorator := safe_infer(item), nodes.FunctionDef)
            and decorator.qname() == "typing.final"
            for item in owner.decorators.nodes
        )
    ):
        return None
    return owner


def service_has_yield(owner: nodes.ClassDef) -> bool:
    seen: set[str] = set()
    for base in (owner, *inherited_bases(owner)):
        for name, bindings in base.locals.items():
            if name in seen:
                continue
            seen.add(name)
            if (
                len(bindings) == 1
                and isinstance(binding := bindings[0], nodes.AssignName)
                and isinstance(
                    statement := binding.parent, nodes.Assign | nodes.AnnAssign
                )
                and yielding_dependency(statement.value)
            ):
                return True
    return False


def declared_method(call: nodes.Call) -> nodes.AsyncFunctionDef | None:
    action, _ = partial_target(call.func)
    if not isinstance(action, nodes.Attribute):
        return None
    owner = fresh_service(call)
    if owner is None:
        return None
    bases = (owner, *inherited_bases(owner))
    if any(
        "__getattribute__" in base.locals and base.qname() != "builtins.object"
        for base in bases
    ):
        return None
    definitions = next(
        (
            base.locals[action.attrname]
            for base in bases
            if action.attrname in base.locals
        ),
        None,
    )
    if (
        definitions is not None
        and len(definitions) == 1
        and isinstance(method := definitions[0], nodes.AsyncFunctionDef)
        and method.decorators
        and all(
            service_decorator(*decorator_path(decorator))
            for decorator in method.decorators.nodes
        )
    ):
        return method
    return None


def partial_target(expr: nodes.NodeNG) -> tuple[nodes.NodeNG, list[nodes.Call]]:
    partials: list[nodes.Call] = []
    while (
        isinstance(expr, nodes.Call)
        and isinstance(expr.func, nodes.Name)
        and imported_symbol(expr.func, "functools", "partial")
        and expr.args
    ):
        arguments = [*expr.args[1:], *(kw.value for kw in expr.keywords)]
        if any(
            decorator_path(argument)[0] == ("functools", "Placeholder")
            for argument in arguments
        ):
            return expr, []
        partials.append(expr)
        expr = expr.args[0]
    return expr, partials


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
        expression, partials = partial_target(node.func)
        target = safe_infer(expression)
        bound = isinstance(target, BoundMethod)
        if target is None or target is Uninferable:
            method = declared_method(node)
            if method is not None:
                target, bound = method, True
        while isinstance(target, UnboundMethod):
            target = target._proxied
        if (
            isinstance(target, nodes.AsyncFunctionDef)
            and service_decorated(target)
            and not target.is_generator()
            and (typed_stream(target) or returns_generator(target))
            and (
                decorator_has_yield(target)
                or resolves_yield(target, node, bound=bound, partials=partials)
                or (
                    bound
                    and (owner := fresh_service(node) or final_service(node))
                    is not None
                    and service_has_yield(owner)
                )
            )
        ):
            self.add_message(
                "unmanaged-yield-stream", node=node, args=(target.name,)
            )
