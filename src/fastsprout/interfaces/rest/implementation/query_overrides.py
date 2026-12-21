"""Keep query schemas intact when FastAPI rebuilds dependencies."""

from collections.abc import Awaitable, Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from functools import partial, update_wrapper
from inspect import Parameter, Signature
from typing import Annotated, Never, cast, get_args, get_origin

from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.dependencies.utils import get_dependant, get_typed_signature
from fastapi.exceptions import (
    RequestValidationError,
    WebSocketRequestValidationError,
)
from fastapi.params import Depends, Query
from fastapi.routing import APIRoute, APIRouter, APIWebSocketRoute
from fastapi.security.base import SecurityBase
from starlette._utils import is_async_callable
from starlette.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection, Request
from starlette.responses import Response

from fastsprout.core.types.aliases import resolve_alias, resolve_type_parameters

from .core_security import (
    CORE_SECURITY_ATTRIBUTE,
    CoreSecurityDependency,
    core_override_active,
    resolve_core_override,
)
from .deferred_core import DEFERRED_CORE_ATTRIBUTE, DeferredCore
from .execution import adapt_request_provider
from .nested_security import core_native_override, core_roots, route_core_roots
from .openapi import ExceptionHandlers
from .query_errors import translate_query_error
from .query_models import prepare_query_model

__all__ = [
    "VALIDATION_ERRORS",
    "QueryOverrides",
    "query_markers",
    "scoped_core_overrides",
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


def native_target(
    original: Dependency,
    target: object,
    overrides: dict[Dependency, Dependency],
    security: tuple[SecurityBase, ...],
    owner: object,
) -> object:
    if any(original is item for item in security) and original in overrides:
        return adapt_request_provider(overrides[original], owner, overrides)
    adapted = getattr(original, "__fastsprout_request_provider__", None)
    if isinstance(adapted, tuple) and len(adapted) == 2:
        source, owner = adapted
        if callable(source):
            replacement = overrides.get(source)
            return adapt_request_provider(
                replacement if replacement is not None else source,
                owner,
                overrides,
            )
    return target


def core_target(
    core: CoreSecurityDependency, overrides: dict[Dependency, Dependency]
) -> Dependency:
    replacement = core_native_override(core, overrides) if core.route else None
    if replacement is not None:
        return adapt_request_provider(replacement, core.owner, overrides)
    return resolve_core_override(core, overrides)


class QueryOverrides:
    def __init__(
        self,
        parent: FastAPI | None,
        core: list[CoreSecurityDependency] | None = None,
        security: tuple[SecurityBase, ...] = (),
        owner: object = None,
    ) -> None:
        self.parent = parent
        self.core: list[CoreSecurityDependency] = (
            core if core is not None else []
        )
        self.security = security
        self.owner = owner

    @property
    def dependency_overrides(self) -> "QueryOverrides":
        return self

    def __bool__(self) -> bool:
        return bool(self.parent and self.parent.dependency_overrides) or any(
            core_override_active(tag) for tag in self.core
        )

    def get(self, original: Dependency, default: object) -> object:
        overrides = (
            cast(dict[Dependency, Dependency], self.parent.dependency_overrides)
            if self.parent is not None
            else {}
        )
        core = getattr(original, CORE_SECURITY_ATTRIBUTE, None)
        target: object
        if (
            isinstance(core, CoreSecurityDependency)
            and core.deferred
            and (
                (
                    not core.root
                    and core_native_override(core, overrides) is not None
                )
                or not core_override_active(core)
            )
        ):
            if core.exposed and isinstance(original, partial):
                return self.get(original.func, original.func)
            return original
        if isinstance(core, CoreSecurityDependency):
            target = core_target(core, overrides)
        else:
            target = overrides.get(original)
            if target is None:
                target = default
            target = native_target(
                original, target, overrides, self.security, self.owner
            )
        function = cast(Dependency, target)
        signature = get_typed_signature(function)
        projected = Signature(
            [project(parameter) for parameter in signature.parameters.values()]
        )
        wrapped = update_wrapper(partial(function), function)
        vars(wrapped)["__signature__"] = projected
        return wrapped


def collect_core_dependencies(
    dependant: Dependant, tracked: list[CoreSecurityDependency]
) -> None:
    tag = getattr(dependant.call, CORE_SECURITY_ATTRIBUTE, None)
    if isinstance(tag, CoreSecurityDependency) and tag not in tracked:
        tracked.append(tag)
    for child in dependant.dependencies:
        collect_core_dependencies(child, tracked)


@contextmanager
def scoped_core_overrides(
    router: APIRouter,
    handler: Callable[..., object],
    dependencies: Sequence[Depends] = (),
    owner: object = None,
) -> Iterator[None]:
    tracked = list(core_roots(handler))
    tracked.extend(route_core_roots(dependencies))
    additions = getattr(handler, DEFERRED_CORE_ATTRIBUTE, ())
    tracked.extend(
        item.tag for item in additions if isinstance(item, DeferredCore)
    )
    security = tuple(
        item.dependency
        for item in dependencies
        if isinstance(item.dependency, SecurityBase)
    )
    if not tracked and not security:
        yield
        return
    original = router.dependency_overrides_provider
    parent = (
        original.parent if isinstance(original, QueryOverrides) else original
    )
    scoped = QueryOverrides(parent, tracked, security, owner)
    router.dependency_overrides_provider = scoped
    try:
        yield
        route = router.routes[-1]
        if isinstance(route, APIRoute | APIWebSocketRoute):
            for item in additions:
                if isinstance(item, DeferredCore):
                    route.dependant.dependencies.append(
                        get_dependant(
                            path=route.path_format,
                            call=item.provider,
                            name=item.hidden,
                            use_cache=item.tag.marker.use_cache,
                            scope="request",
                        )
                    )
            collect_core_dependencies(route.dependant, scoped.core)
    finally:
        router.dependency_overrides_provider = original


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
