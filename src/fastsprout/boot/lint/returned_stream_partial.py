"""Resolve direct partial calls without guessing mutable partial state."""

import astroid.nodes as nodes

from .interface_decorators import decorator_path, imported_symbol

__all__ = ["partial_arguments", "partial_target"]


def placeholder(value: nodes.NodeNG) -> bool:
    return decorator_path(value)[0] == ("functools", "Placeholder")


def partial_target(expr: nodes.NodeNG) -> tuple[nodes.NodeNG, list[nodes.Call]]:
    partials: list[nodes.Call] = []
    while (
        isinstance(expr, nodes.Call)
        and isinstance(expr.func, nodes.Name)
        and imported_symbol(expr.func, "functools", "partial")
        and expr.args
    ):
        partials.append(expr)
        expr = expr.args[0]
    return expr, partials


def partial_size(partials: list[nodes.Call]) -> tuple[int, int] | None:
    holes = 0
    size = 0
    for part in reversed(partials):
        args = part.args[1:]
        if (args and placeholder(args[-1])) or any(
            not isinstance(arg, nodes.Const) and not placeholder(arg)
            for arg in args
        ):
            return None
        filled = min(holes, len(args))
        holes -= filled
        size += len(args) - filled
        holes += sum(placeholder(arg) for arg in args)
    return size, holes


def partial_arguments(
    call: nodes.Call,
    partials: list[nodes.Call],
    action: nodes.AsyncFunctionDef,
    *,
    bound: bool,
) -> int | None:
    arguments = [arg for part in partials for arg in part.args[1:]]
    values = [
        *arguments,
        *(key.value for part in partials for key in part.keywords),
    ]
    if not any(placeholder(value) for value in values):
        return len(call.args) + len(arguments)
    if (
        call.keywords
        or any(part.keywords for part in partials)
        or any(isinstance(arg, nodes.Starred) for arg in call.args)
        or action.args.vararg
        or action.args.kwarg
        or any(value is None for value in action.args.kw_defaults or ())
        or (result := partial_size(partials)) is None
    ):
        return None
    size, holes = result
    if holes > len(call.args):
        return None
    size += len(call.args) - holes
    parameters = [*(action.args.posonlyargs or ()), *(action.args.args or ())]
    required = len(parameters) - len(action.args.defaults or ())
    return size if required <= size + bound <= len(parameters) else None
