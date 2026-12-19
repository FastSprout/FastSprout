"""Keep query schemas intact when FastAPI rebuilds dependencies."""

from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from functools import partial, update_wrapper
from inspect import Parameter, Signature
from typing import Annotated, Never, cast, get_args, get_origin

from fastapi import FastAPI
from fastapi.dependencies.utils import get_typed_signature
from fastapi.exceptions import (
    RequestValidationError,
    WebSocketRequestValidationError,
)
from fastapi.params import Query
from starlette._utils import is_async_callable
from starlette.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection, Request
from starlette.responses import Response

from fastsprout.core.types.aliases import resolve_alias, resolve_type_parameters

from .execution import adapt_request_provider
from .openapi import ExceptionHandlers
from .query_errors import translate_query_error
from .query_models import prepare_query_model

__all__ = [
    "VALIDATION_ERRORS",
    "QueryOverrides",
    "query_markers",
    "validation_handlers",
]

type Handler = Callable[[Request, Never], Response | Awaitable[Response]]
type Dependency = Callable[..., object]

query_markers: ContextVar[dict[str, dict[str, str]] | None] = ContextVar(
    "rest_query_markers", default=None
)
VALIDATION_ERRORS = (RequestValidationError, WebSocketRequestValidationError)


def project(parameter: Parameter) -> Parameter:
    model, generics, metadata = resolve_alias(parameter.annotation)
    model = resolve_type_parameters(model, generics)
    marker = next(
        (value for value in reversed(metadata) if isinstance(value, Query)),
        parameter.default,
    )
    result = prepare_query_model(parameter, marker, model, metadata)
    annotation = result.annotation
    if get_origin(annotation) is Annotated:
        annotation = get_args(annotation)[0]
    if isinstance(annotation, type):
        attrs = vars(annotation)
        name = attrs.get("__fastsprout_query_marker__")
        aliases = attrs.get("__fastsprout_query_aliases__")
        current = query_markers.get()
        if (
            isinstance(name, str)
            and isinstance(aliases, dict)
            and current is not None
        ):
            current[name] = aliases
    return result


class QueryOverrides:
    def __init__(self, parent: FastAPI) -> None:
        self.parent = parent

    @property
    def dependency_overrides(self) -> "QueryOverrides":
        return self

    def __bool__(self) -> bool:
        return bool(self.parent.dependency_overrides)

    def get(self, original: Dependency, default: object) -> object:
        target = self.parent.dependency_overrides.get(original, default)
        adapted = getattr(original, "__fastsprout_request_provider__", None)
        if isinstance(adapted, tuple) and len(adapted) == 2:
            source, owner = adapted
            if callable(source):
                replacement = self.parent.dependency_overrides.get(source)
                target = adapt_request_provider(
                    replacement if replacement is not None else source,
                    owner,
                    self.parent.dependency_overrides,
                )
        function = cast(Dependency, target)
        signature = get_typed_signature(function)
        projected = Signature(
            [project(parameter) for parameter in signature.parameters.values()]
        )
        wrapped = update_wrapper(partial(function), function)
        vars(wrapped)["__signature__"] = projected
        return wrapped


def translate_errors(
    connection: HTTPConnection,
    error: RequestValidationError | WebSocketRequestValidationError,
) -> None:
    markers = query_markers.get() or {}
    for item in error.errors():
        location = item.get("loc")
        if (
            not isinstance(location, tuple)
            or len(location) < 2
            or location[0] != "query"
        ):
            continue
        marker = location[1]
        if not isinstance(marker, str) or marker not in markers:
            continue
        native = markers[marker]
        reverse = {original: alias for alias, original in native.items()}
        translate_query_error(
            item,
            dict(connection.query_params),
            ("query",),
            native,
            reverse,
            marker,
        )


def translate_handler(handler: Handler) -> Handler:
    async def handle(
        connection: HTTPConnection,
        error: RequestValidationError | WebSocketRequestValidationError,
    ) -> object:
        translate_errors(connection, error)
        if is_async_callable(handler):
            invoke = cast(
                Callable[[HTTPConnection, Exception], Awaitable[object]],
                handler,
            )
            return await invoke(connection, error)
        invoke_sync = cast(
            Callable[[HTTPConnection, Exception], object], handler
        )
        return await run_in_threadpool(invoke_sync, connection, error)

    return cast(Handler, handle)


async def reraise(_: HTTPConnection, error: Exception) -> Never:
    raise error


def validation_handlers(handlers: ExceptionHandlers) -> ExceptionHandlers:
    result: ExceptionHandlers = {}
    for error in VALIDATION_ERRORS:
        handler = next(
            (
                handlers[base]
                for base in error.__mro__
                if base is not Exception and base in handlers
            ),
            cast(Handler, reraise),
        )
        result[error] = translate_handler(handler)
    return result
