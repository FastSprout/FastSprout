"""Identify potentially escaping HTTP errors without executing actions."""

import ast
from collections.abc import Callable
from functools import lru_cache
from http import HTTPStatus
from textwrap import dedent
from types import FunctionType

from fastsprout.interfaces.common.implementation.source import (
    HandlerGroups,
    Raises,
    branches,
    definitions,
    literal_arguments,
    literal_mapping,
    literal_truth,
)
from fastsprout.interfaces.common.implementation.source.resolution import (
    direct_return,
    resolve,
)

__all__ = [
    "call_status_argument",
    "keyword_mappings",
    "raised_calls",
    "response_status",
    "safe_return_branches",
    "status_condition",
    "status_lookup",
    "uses_error_status",
]


def call_status_argument(call: ast.Call) -> ast.expr | None:
    positional = literal_arguments(call.args)
    names = ("status_code", "detail", "headers")
    if positional is None or len(positional) > len(names):
        return None
    arguments: dict[str, ast.expr] = dict(zip(names, positional, strict=False))
    for keyword in call.keywords:
        mapping = (
            {keyword.arg: keyword.value}
            if keyword.arg is not None
            else literal_mapping(keyword.value) or {}
        )
        if mapping.keys() & arguments.keys():
            return None
        arguments.update(mapping)
    if arguments.keys() - names:
        return None
    return arguments.get("status_code")


def keyword_mappings(
    call: ast.Call, *, strict: bool = False
) -> list[dict[str, ast.expr] | None]:
    return [
        {keyword.arg: keyword.value}
        if keyword.arg is not None
        else literal_mapping(keyword.value, strict=strict)
        for keyword in call.keywords
    ]


def response_status(call: ast.Call) -> ast.expr | None:
    args = literal_arguments(call.args, known_before_dynamic=2)
    if args is None:
        return None
    mappings = keyword_mappings(call)
    if any(mapping is None for mapping in mappings):
        return None
    statuses = [
        mapping["status_code"]
        for mapping in mappings
        if mapping is not None and "status_code" in mapping
    ]
    if len(args) > 1:
        statuses.append(args[1])
    return statuses[0] if len(statuses) == 1 else None


def uses_error_status(expression: ast.expr, error: str) -> bool:
    return (
        isinstance(expression, ast.Attribute)
        and expression.attr == "status_code"
        and isinstance(expression.value, ast.Name)
        and expression.value.id == error
    )


def status_condition(
    condition: ast.expr, error: str, code: int, target: FunctionType
) -> bool | None:
    match condition:
        case ast.Compare(left=left, ops=[ast.Eq()], comparators=[right]):
            if uses_error_status(right, error):
                left, right = right, left
            if uses_error_status(left, error):
                resolved = resolve(right, target)
                if (kind := type(resolved)) is int or kind is HTTPStatus:
                    return code == resolved
    return literal_truth(condition)


def status_lookup(
    expression: ast.expr, error: str, target: FunctionType
) -> tuple[dict[int, ast.expr], ast.expr | None] | None:
    fallback = None
    match expression:
        case ast.Subscript(value=ast.Dict() as mapping, slice=key):
            pass
        case ast.Call(
            func=ast.Attribute(value=ast.Dict() as mapping, attr="get"),
            args=[key, *defaults],
            keywords=[],
        ) if len(defaults) < 2:
            fallback = defaults[0] if defaults else None
        case _:
            return None
    if not uses_error_status(key, error):
        return None
    values = status_mapping(mapping, target)
    return (values, fallback) if values is not None else None


def status_mapping(
    mapping: ast.Dict, target: FunctionType
) -> dict[int, ast.expr] | None:
    values: dict[int, ast.expr] = {}
    for key, value in zip(mapping.keys, mapping.values, strict=True):
        if key is None:
            return None
        resolved = resolve(key, target)
        if type(resolved) in (int, HTTPStatus) and isinstance(resolved, int):
            values[resolved] = value
        else:
            return None
    return values


def safe_return_branches(
    source: str, *, safe_call: Callable[[ast.Call], bool] | None = None
) -> tuple[ast.expr, ...]:
    if (result := direct_return(source)) is None:
        return ()
    alternatives = tuple(branches(result))
    calls = {
        node.value if isinstance(node, ast.Await) else node
        for node in alternatives
    }
    # A condition or argument evaluation might change the exception.
    if any(
        node not in calls
        and (
            isinstance(node, ast.NamedExpr)
            or (
                isinstance(node, ast.Call)
                and (safe_call is None or not safe_call(node))
            )
        )
        for node in ast.walk(result)
    ):
        return ()
    return alternatives


@lru_cache(maxsize=256)
def raised_calls(
    source: str, name: str
) -> tuple[tuple[ast.expr, HandlerGroups], ...]:
    try:
        tree = ast.parse(dedent(source))
    except SyntaxError:
        return ()
    for qualified, _, node in definitions(tree):
        if qualified == name:
            visitor = Raises()
            visitor.visit_statements(node.body)
            changed = {
                ast.dump(item.value)
                for item in ast.walk(node)
                if isinstance(item, ast.Attribute)
                and item.attr == "status_code"
                and isinstance(item.ctx, ast.Store | ast.Del)
            }
            return tuple(
                (call, handlers)
                for call, handlers in visitor.calls
                if isinstance(call, ast.Call) or ast.dump(call) not in changed
            )
    return ()
