"""Resolve request-dependent fields within an action's resource scope."""

from collections.abc import AsyncGenerator, Callable, Generator
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from contextvars import ContextVar
from inspect import (
    isasyncgenfunction,
    isgeneratorfunction,
    signature,
    unwrap,
)

from fastapi import BackgroundTasks
from fastapi.concurrency import contextmanager_in_threadpool
from fastapi.dependencies.utils import get_dependant, solve_dependencies
from fastapi.routing import APIRoute, APIWebSocketRoute
from fastapi.types import DependencyCacheKey
from starlette.requests import HTTPConnection, Request
from starlette.responses import Response
from starlette.websockets import WebSocket

from fastsprout.core.depends.marker import Depends
from fastsprout.core.depends.scope import dependency_resources
from fastsprout.core.exceptions import FastSproutError
from fastsprout.interfaces.common.implementation.contract import (
    publish_signature,
)

from ..exceptions import (
    RestRequestValidationError,
    RestWebSocketRequestValidationError,
)
from .execution import adapt_request_provider

__all__ = ["resolve_native_field"]

type Provider = Callable[..., object]
type NativeCache = dict[DependencyCacheKey, object]

native_caches: ContextVar[dict[AsyncExitStack, NativeCache] | None] = (
    ContextVar("rest_native_dependency_caches", default=None)
)


def action_cache(stack: AsyncExitStack) -> NativeCache:
    caches = native_caches.get()
    if caches is None:
        caches = {}
        native_caches.set(caches)
    if stack not in caches:
        caches[stack] = {}
        stack.callback(caches.pop, stack, None)
    return caches[stack]


def generator_provider(target: Provider) -> bool:
    actual = unwrap(target)
    call = type(actual).__call__
    return (
        isasyncgenfunction(actual)
        or isasyncgenfunction(call)
        or isgeneratorfunction(actual)
        or isgeneratorfunction(call)
    )


class ActionOverrides:
    def __init__(self, original: object, stack: AsyncExitStack) -> None:
        self.original = original
        self.stack = stack

    @property
    def dependency_overrides(self) -> "ActionOverrides":
        return self

    def get(self, original: Provider, default: Provider) -> Provider:
        target = self.override(original, default)
        if not callable(target):
            raise FastSproutError(
                f"A dependency override must be callable, got {type(target).__name__}"
            )
        if not generator_provider(target):
            return target

        async def resolve(**values: object) -> object:
            return await self.enter(target, values)

        publish_signature(resolve, signature(target))
        return resolve

    def override(self, original: Provider, default: Provider) -> object:
        overrides = getattr(self.original, "dependency_overrides", {})
        target = overrides.get(original, default) if overrides else default
        source = getattr(original, "__fastsprout_request_provider__", None)
        if (
            target is default
            and isinstance(source, tuple)
            and len(source) == 2
            and callable(source[0])
        ):
            target = overrides.get(source[0], default)
        return target

    async def enter(
        self, target: Provider, values: dict[str, object]
    ) -> object:
        result = target(**values)
        if isinstance(result, AsyncGenerator):
            return await self.stack.enter_async_context(
                asynccontextmanager(lambda: result)()
            )
        if isinstance(result, Generator):
            return await self.stack.enter_async_context(
                contextmanager_in_threadpool(contextmanager(lambda: result)())
            )
        raise FastSproutError(
            f"Expected a generator from dependency, got {type(result).__name__}"
        )


def field_route(
    connection: Request | WebSocket,
) -> APIRoute | APIWebSocketRoute:
    route = connection.scope.get("route")
    if not isinstance(route, (APIRoute, APIWebSocketRoute)):
        raise FastSproutError("A native dependency needs an active route")
    return route


def native_connection(connection: HTTPConnection) -> Request | WebSocket:
    if not isinstance(connection, (Request, WebSocket)):
        raise FastSproutError(
            "A native dependency needs a request or WebSocket"
        )
    return connection


async def resolve_native_field(
    owner: object,
    provider: Provider,
    connection: HTTPConnection,
    background: BackgroundTasks,
    response: Response,
    *,
    use_cache: bool,
) -> object:
    connection = native_connection(connection)
    stack = dependency_resources.get()
    if stack is None:
        raise FastSproutError(
            "A native dependency needs an action resource scope"
        )
    route = field_route(connection)
    original = getattr(route, "dependency_overrides_provider", connection.app)
    proxy = ActionOverrides(original, stack)
    dependency = Depends(provider, use_cache=use_cache)

    dependant = get_dependant(
        path=route.path,
        call=adapt_request_provider(lambda value=dependency: value, owner),
    )
    body = getattr(connection, "_form", None)
    if body is None:
        body = getattr(connection, "_json", getattr(connection, "_body", None))
    solved = await solve_dependencies(
        request=connection,
        dependant=dependant,
        body=body,
        background_tasks=background,
        response=response,
        dependency_cache=action_cache(stack),
        dependency_overrides_provider=proxy,
        async_exit_stack=stack,
        embed_body_fields=getattr(route, "_embed_body_fields", False),
    )
    if solved.errors:
        error = (
            RestWebSocketRequestValidationError
            if isinstance(connection, WebSocket)
            else RestRequestValidationError
        )
        raise error(solved.errors)
    return solved.values["value"]
