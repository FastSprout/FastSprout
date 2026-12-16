"""Find statically declared HTTP errors without executing an action."""

import ast
import inspect
from collections.abc import Iterator
from enum import Enum
from sys import modules
from types import FunctionType
from typing import cast

from fastapi import HTTPException
from starlette.exceptions import HTTPException as StarletteHTTPException

from fastsprout.interfaces.common.implementation.callable import (
    original_function,
)
from fastsprout.interfaces.common.implementation.metadata import (
    packaged_documentation,
)
from fastsprout.interfaces.common.implementation.source import (
    HandlerGroups,
    branches,
    function_source,
)
from fastsprout.interfaces.common.implementation.source.resolution import (
    catches,
    resolve,
)

from .constructor import fixed_constructor
from .syntax import (
    call_status_argument,
    raised_calls,
)

__all__ = [
    "declared_http_errors",
    "exception_cases",
    "source_exception_cases",
    "status_codes",
]


def changes_caught_error(
    statement: ast.stmt, name: str | None
) -> tuple[bool, bool]:
    if name is None:
        return False, False
    nodes = tuple(ast.walk(statement))
    return (
        any(
            isinstance(node, ast.Name)
            and node.id == name
            and isinstance(node.ctx, ast.Store | ast.Del)
            for node in nodes
        ),
        any(
            isinstance(node, ast.Attribute)
            and node.attr == "status_code"
            and isinstance(node.value, ast.Name)
            and node.value.id == name
            and isinstance(node.ctx, ast.Store | ast.Del)
            for node in nodes
        ),
    )


def conditional_reraises(statement: ast.stmt, name: str | None) -> bool:
    if not isinstance(statement, ast.If):
        return False
    bodies = (statement.body, statement.orelse)
    if (
        isinstance(statement.test, ast.Constant)
        and type(statement.test.value) is bool
    ):
        bodies = (bodies[not statement.test.value],)
    return any(
        reraises(ast.ExceptHandler(type=None, name=name, body=body))
        for body in bodies
    )


def reraises(handler: ast.ExceptHandler) -> bool:
    rebound = False
    status_changed = False
    for statement in handler.body:
        if not (rebound or status_changed) and conditional_reraises(
            statement, handler.name
        ):
            return True
        if isinstance(statement, ast.Raise):
            return not status_changed and (
                statement.exc is None
                or (
                    not rebound
                    and handler.name is not None
                    and isinstance(statement.exc, ast.Name)
                    and statement.exc.id == handler.name
                )
            )
        if isinstance(statement, ast.Return | ast.Break | ast.Continue):
            return False
        name_changed, status_changed_here = changes_caught_error(
            statement, handler.name
        )
        rebound |= name_changed
        status_changed |= status_changed_here
    return False


def handled(
    group: ast.Try | ast.TryStar,
    exception: type[Exception],
    function: FunctionType,
) -> bool:
    for handler in group.handlers:
        match = catches(handler.type, exception, function)
        if match is False:
            continue
        if isinstance(group, ast.TryStar) or not reraises(handler):
            return True
        if match is True:
            return False
    return False


def status_codes(value: ast.expr, function: FunctionType) -> set[int]:
    return {
        code
        for expression in branches(value)
        for code in http_codes(resolve(expression, function))
    }


def http_codes(code: object) -> set[int]:
    kind = type(code)
    if issubclass(kind, Enum) and issubclass(kind, int):
        code = int.__int__(cast(int, code))
    return {code} if type(code) is int and 100 <= code <= 599 else set()


def bound_arguments(
    signature: inspect.Signature, call: ast.Call | None
) -> dict[str, ast.expr] | None:
    args = call.args if call is not None else []
    kwargs = call.keywords if call is not None else []
    named = {item.arg: item.value for item in kwargs if item.arg is not None}
    if len(named) != len(kwargs) or any(
        isinstance(arg, ast.Starred) for arg in args
    ):
        return None
    try:
        return signature.bind(*args, **named).arguments
    except TypeError:
        return None


def forwarded_status(
    call: ast.Call | None, exception: type, function: FunctionType
) -> set[int]:
    if (fixed := fixed_constructor(exception)) is None:
        return set()
    initializer, inner_call, signature = fixed
    supplied = bound_arguments(signature, call)
    argument = call_status_argument(inner_call)
    if supplied is None or (
        signature.parameters and isinstance(argument, ast.IfExp)
    ):
        return set()
    if isinstance(argument, ast.Name) and argument.id in signature.parameters:
        if argument.id in supplied:
            return status_codes(supplied[argument.id], function)
        return http_codes(signature.parameters[argument.id].default)
    return (
        status_codes(argument, initializer) if argument is not None else set()
    )


def constructor_status(
    call: ast.Call | None, exception: type, function: FunctionType
) -> set[int]:
    if call is None or inspect.getattr_static(exception, "__init__") not in (
        HTTPException.__init__,
        StarletteHTTPException.__init__,
    ):
        return forwarded_status(call, exception, function)
    argument = call_status_argument(call)
    return status_codes(argument, function) if argument is not None else set()


def exception_case(
    call: ast.expr,
    handlers: HandlerGroups,
    function: FunctionType,
) -> tuple[type[Exception], set[int]] | None:
    target = resolve(
        call.func if isinstance(call, ast.Call) else call, function
    )
    target_type = type(target)
    exception = (
        target_type
        if issubclass(target_type, Exception)
        else cast(type, target)
    )
    if not issubclass(type(exception), type) or not issubclass(
        exception, Exception
    ):
        return None
    if any(handled(group, exception, function) for group in handlers):
        return None
    codes: set[int] = set()
    if issubclass(target_type, StarletteHTTPException) and not isinstance(
        call, ast.Call
    ):
        codes = http_codes(inspect.getattr_static(target, "status_code", None))
    elif issubclass(exception, StarletteHTTPException):
        codes = constructor_status(
            call if isinstance(call, ast.Call) else None, exception, function
        )
    return exception, codes


def exception_cases(
    action: object,
) -> Iterator[tuple[type[Exception], set[int]]]:
    function = original_function(action)
    if function is None:
        return
    if (source := function_source(function)) is None:
        yield from packaged_cases(packaged_documentation(function, "rest"))
        return
    yield from source_exception_cases(function, source)


def source_exception_cases(
    function: FunctionType, source: str
) -> Iterator[tuple[type[Exception], set[int]]]:
    for call, handlers in raised_calls(source, function.__code__.co_name):
        if (case := exception_case(call, handlers, function)) is not None:
            yield case


def packaged_case(entry: object) -> tuple[type[Exception], set[int]] | None:
    if not isinstance(entry, list) or len(entry) < 2:
        return None
    module, name, *statuses = entry
    if not isinstance(module, str) or not isinstance(name, str):
        return None
    target: object = modules.get(module)
    for part in name.split("."):
        target = inspect.getattr_static(target, part, None)
    if isinstance(target, type) and issubclass(target, Exception):
        return target, {
            code
            for code in statuses
            if type(code) is int and 100 <= code <= 599
        }
    return None


def packaged_cases(
    document: object,
) -> Iterator[tuple[type[Exception], set[int]]]:
    if isinstance(document, list):
        for entry in document:
            if (case := packaged_case(entry)) is not None:
                yield case


def declared_http_errors(action: object) -> set[int]:
    return {code for _, codes in exception_cases(action) for code in codes}
