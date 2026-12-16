"""Find statuses returned by native FastAPI exception handlers."""

import ast
import inspect
from collections.abc import Callable
from types import FunctionType

from fastapi import FastAPI, status
from fastapi.dependencies.utils import get_flat_params
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import ORJSONResponse, UJSONResponse
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException
from starlette.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)

from fastsprout.interfaces.common.implementation.callable import (
    original_function,
)
from fastsprout.interfaces.common.implementation.source import (
    branches,
    function_source,
    literal_arguments,
    return_calls,
)
from fastsprout.interfaces.common.implementation.source.resolution import (
    resolve,
)

from .exception import (
    exception_cases,
    status_codes,
)
from .exception.syntax import (
    keyword_mappings,
    response_status,
    safe_return_branches,
    status_condition,
    status_lookup,
    uses_error_status,
)

__all__ = ["handler_errors", "response_default_status", "validation_statuses"]


RESPONSE_TYPES = (
    Response,
    JSONResponse,
    PlainTextResponse,
    HTMLResponse,
    RedirectResponse,
    StreamingResponse,
    FileResponse,
    ORJSONResponse,
    UJSONResponse,
)


def response_default_status(response: type[Response]) -> int | None:
    try:
        initializer = inspect.getattr_static(response, "__init__")
        if isinstance(initializer, classmethod | staticmethod):
            initializer = initializer.__func__
        initializer = inspect.unwrap(
            initializer,
            stop=lambda item: getattr(item, "__signature__", None) is not None,
        )
        if isinstance(initializer, FunctionType) and not (
            getattr(initializer, "__signature__", None)
            or getattr(initializer, "__text_signature__", None)
        ):
            original = initializer
            initializer = FunctionType(
                original.__code__,
                original.__globals__,
                original.__name__,
                original.__defaults__,
                original.__closure__,
            )
            initializer.__kwdefaults__ = original.__kwdefaults__
        parameter = inspect.signature(initializer).parameters.get("status_code")
    except (TypeError, ValueError):
        return None
    return (
        parameter.default
        if parameter is not None and isinstance(parameter.default, int)
        else None
    )


def known_default(call: ast.Call) -> bool:
    args = literal_arguments(call.args, known_before_dynamic=2)
    return (
        args is not None
        and len(args) <= 1
        and all(
            mapping is not None and "status_code" not in mapping
            for mapping in keyword_mappings(call, strict=True)
        )
    )


def returned_statuses(
    call: ast.Call,
    target: FunctionType,
    read_status: Callable[[ast.expr], set[int]] | None = None,
) -> set[int]:
    response = resolve(call.func, target)
    if not any(response is cls for cls in RESPONSE_TYPES):
        return set()
    if (status := response_status(call)) is not None:
        return (
            read_status(status) if read_status else status_codes(status, target)
        )
    if known_default(call) and isinstance(response, type):
        if (default := response_default_status(response)) is not None:
            return {default}
    return set()


def forwarded_arguments(call: ast.Call) -> tuple[str, str] | None:
    keywords = {
        keyword.arg: keyword.value
        for keyword in call.keywords
        if keyword.arg is not None
    }
    if len(keywords) != len(call.keywords):
        return None
    try:
        arguments = inspect.signature(http_exception_handler).bind(
            *call.args, **keywords
        )
    except TypeError:
        return None
    match arguments.args:
        case (ast.Name(id=request), ast.Name(id=error)):
            return request, error
    return None


def forwards_http_error(
    alternatives: tuple[ast.expr, ...], target: FunctionType
) -> bool:
    return target.__code__.co_argcount >= 2 and any(
        isinstance(result, ast.Await)
        and isinstance(call := result.value, ast.Call)
        and resolve(call.func, target) is http_exception_handler
        and forwarded_arguments(call) == target.__code__.co_varnames[:2]
        for result in alternatives
    )


def mapped_http_status(
    expression: ast.expr, error: str, code: int, target: FunctionType
) -> set[int]:
    if uses_error_status(expression, error):
        return {code}
    if (lookup := status_lookup(expression, error, target)) is not None:
        values, fallback = lookup
        if (value := values.get(code, fallback)) is not None:
            return (
                {code}
                if uses_error_status(value, error)
                else status_codes(value, target)
            )
    return status_codes(expression, target)


def http_handler_statuses(
    source: str, target: FunctionType, code: int
) -> set[int] | None:
    if target.__code__.co_argcount < 2:
        return None
    error = target.__code__.co_varnames[1]
    alternatives = safe_return_branches(
        source,
        safe_call=lambda call: status_lookup(call, error, target) is not None,
    )
    if not alternatives:
        return None

    def read_status(expression: ast.expr) -> set[int]:
        return {
            status
            for branch in branches(
                expression,
                lambda test: status_condition(test, error, code, target),
            )
            for status in mapped_http_status(branch, error, code, target)
        }

    statuses = {
        status
        for call in alternatives
        if isinstance(call, ast.Call)
        for status in returned_statuses(call, target, read_status)
    }
    if forwards_http_error(alternatives, target):
        statuses.add(code)
    return statuses


def handler_statuses(handler: object, http_code: int | None = None) -> set[int]:
    # shortcut: declare responses for statuses that are only known at runtime.
    target = original_function(handler)
    if target is None:
        return set()
    if (source := function_source(target)) is None:
        return set()
    if http_code is not None:
        statuses = http_handler_statuses(source, target, http_code)
        if statuses is not None:
            return statuses
    return {
        code
        for result in return_calls(source, target.__code__.co_name)
        for code in returned_statuses(result, target)
    }


def handler_errors(action: object, app: "FastAPI") -> set[int]:
    return {
        status
        for exception, codes in exception_cases(action)
        for status in mapped_errors(app, exception, codes)
    }


def validation_statuses(route: "APIRoute", app: "FastAPI") -> set[int]:
    codes: set[int] = set()
    request_handler = app.exception_handlers.get(RequestValidationError)
    if request_handler is not request_validation_exception_handler and (
        route.body_field is not None or get_flat_params(route.dependant)
    ):
        codes.update(mapped_errors(app, RequestValidationError, set()))
        # FastAPI supplies its own 422 response and schema.
        codes.discard(status.HTTP_422_UNPROCESSABLE_CONTENT)
    if route.response_field is not None:
        codes.update(
            mapped_errors(
                app, ResponseValidationError, set(), allow_server_fallback=False
            )
        )
    return codes


def mapped_errors(
    app: "FastAPI",
    exception: type[Exception],
    codes: set[int],
    *,
    allow_server_fallback: bool = True,
) -> set[int]:
    handler = next(
        (
            app.exception_handlers[base]
            for base in exception.__mro__
            if base is not Exception and base in app.exception_handlers
        ),
        None,
    )
    if not issubclass(exception, HTTPException):
        if handler is None and allow_server_fallback and not app.debug:
            handler = next(
                (
                    value
                    for key, value in reversed(app.exception_handlers.items())
                    if key is Exception or key == 500
                ),
                None,
            )
        return handler_statuses(handler)
    results: set[int] = set()
    for code in codes:
        selected = (
            app.exception_handlers.get(code, handler)
            if code != 500
            else handler
        )
        if selected is http_exception_handler or selected is None:
            results.add(code)
        else:
            results.update(handler_statuses(selected, code))
    return results
