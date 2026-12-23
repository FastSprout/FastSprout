"""Keep REST request state and response resources scoped to their owner."""

from collections.abc import (
    AsyncGenerator,
    Awaitable,
    Callable,
    Iterator,
    Mapping,
    MutableMapping,
)
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from contextvars import ContextVar
from functools import wraps
from typing import Never, cast

from anyio import CancelScope
from fastapi import FastAPI
from starlette._utils import is_async_callable
from starlette.concurrency import run_in_threadpool
from starlette.middleware.errors import ServerErrorMiddleware
from starlette.requests import HTTPConnection, Request
from starlette.responses import Response, StreamingResponse
from starlette.routing import BaseRoute, Match
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.protocols.ables import ACloseable

__all__ = [
    "ParentFallbackError",
    "delegated_fallback",
    "preserve_fallback_errors",
    "preserve_parent_root_path",
    "protect_generator",
    "relay_fallback_error",
    "response_exits",
    "serve_mounted",
    "stream_exits",
    "track_body_start",
]

PARENT_ROOT_PATH = "fastsprout.parent_root_path"
PARENT_FALLBACK = "fastsprout.parent_fallback"

stream_exits: ContextVar[AsyncExitStack] = ContextVar("rest_stream_exits")


class ParentFallbackError(FastSproutError):
    """Carry a root fallback error across the version's middleware."""


class ParentFallback:
    def __init__(self, scope: Scope) -> None:
        self.scope = scope
        self.delegated = False
        self.sent = False
        self.error: Exception | None = None

    def publish_route(self, child: Scope) -> None:
        if not self.delegated:
            for key in ("route", "endpoint", "path_params"):
                if key in child:
                    self.scope[key] = child[key]

    @contextmanager
    def finish(self, child: Scope) -> Iterator[None]:
        try:
            yield
        except Exception:
            if self.error is None:
                raise
        finally:
            self.publish_route(child)
        if self.error is not None:
            raise self.error


async def relay_fallback_error(
    connection: HTTPConnection, error: ParentFallbackError
) -> Never:
    raise error


def preserve_fallback_errors(stack: ServerErrorMiddleware) -> ASGIApp:
    async def render(request: Request, error: Exception) -> Response:
        # Send nothing until the root server-error middleware sees the cause.
        if isinstance(error, ParentFallbackError):
            raise error
        handler = stack.handler
        if stack.debug or handler is None:
            response = (
                stack.debug_response if stack.debug else stack.error_response
            )
            return response(request, error)
        if is_async_callable(handler):
            invoke = cast(
                Callable[[Request, Exception], Awaitable[Response]], handler
            )
            return await invoke(request, error)
        return await run_in_threadpool(handler, request, error)

    return ServerErrorMiddleware(stack.app, handler=render)


@asynccontextmanager
async def response_exits() -> AsyncGenerator[None, None]:
    # FastAPI owns the stack until the response is sent, even on disconnect.
    async with AsyncExitStack() as exits:
        token = stream_exits.set(exits)
        try:
            yield
        finally:
            stream_exits.reset(token)


def protect_generator(
    response: StreamingResponse, body: AsyncGenerator[object, None]
) -> None:
    original = response.stream_response

    @wraps(original)
    async def stream(send: Send) -> None:
        with CancelScope() as scope:
            try:
                await original(send)
            except BaseException:
                scope.shield = True
                await body.aclose()
                raise

    response.stream_response = stream


async def close_unstarted(source: ACloseable, started: list[bool]) -> None:
    if not started[0]:
        await source.aclose()


def track_body_start(source: object, exits: AsyncExitStack) -> list[bool]:
    started = [False]
    if isinstance(source, ACloseable):
        exits.push_async_callback(close_unstarted, source, started)
    return started


class MountedState(MutableMapping[str, object]):
    def __init__(
        self, parent: MutableMapping[str, object], local: Mapping[str, object]
    ) -> None:
        self.parent = parent
        self.local: dict[str, object] = dict(local)
        self.local_keys: frozenset[str] = frozenset(local)

    def state_for(self, key: str) -> MutableMapping[str, object]:
        return self.local if key in self.local_keys else self.parent

    def __getitem__(self, key: str) -> object:
        return self.state_for(key)[key]

    def __setitem__(self, key: str, value: object) -> None:
        self.state_for(key)[key] = value

    def __delitem__(self, key: str) -> None:
        del self.state_for(key)[key]

    def __iter__(self) -> Iterator[str]:
        yield from (key for key in self.parent if key not in self.local_keys)
        yield from self.local

    def __len__(self) -> int:
        return len(self.parent.keys() - self.local_keys) + len(self.local)

    def copy(self) -> dict[str, object]:
        return dict(self)


def preserve_parent_root_path(mount: BaseRoute) -> None:
    native_matches = mount.matches

    @wraps(native_matches)
    def matches(scope: Scope) -> tuple[Match, Scope]:
        match, child = native_matches(scope)
        if match is Match.FULL:
            child[PARENT_ROOT_PATH] = scope.get("root_path", "")
        return match, child

    mount.matches = matches


def delegated_fallback(parent: FastAPI) -> ASGIApp:
    async def default(scope: Scope, receive: Receive, send: Send) -> None:
        fallback: ParentFallback = scope[PARENT_FALLBACK]
        root = fallback.scope
        root["app"] = parent
        fallback.delegated = True

        async def send_fallback(message: Message) -> None:
            await send(message)
            fallback.sent = True

        try:
            await parent.router.default(root, receive, send_fallback)
        except Exception as error:
            fallback.error = error
            raise ParentFallbackError from None

    return default


async def serve_mounted(
    app: ASGIApp,
    parent: Scope,
    receive: Receive,
    send: Send,
    lifespan_state: Mapping[str, object],
) -> None:
    state = parent.setdefault("state", {})
    root_path: str | None = parent.pop(PARENT_ROOT_PATH, None)
    child: Scope = dict(parent)
    if root_path is not None:
        parent["root_path"] = root_path
    fallback = ParentFallback(parent)
    child[PARENT_FALLBACK] = fallback
    child["state"] = (
        MountedState(state, lifespan_state) if lifespan_state else state
    )

    first = True

    async def send_with_route(message: Message) -> None:
        nonlocal first
        if fallback.error is not None and not fallback.sent:
            # A version middleware cannot turn a root error into its own response.
            raise ParentFallbackError
        if first:
            # Outer HTTP middleware can resume as soon as headers are sent.
            fallback.publish_route(child)
            first = False
        await send(message)

    with fallback.finish(child):
        await app(child, receive, send_with_route)
