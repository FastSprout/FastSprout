"""Keep a native action's stream alive for the FastAPI response."""

from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Awaitable,
    Callable,
    Iterator,
)
from contextlib import AsyncExitStack, aclosing, asynccontextmanager, suppress
from contextvars import ContextVar
from functools import wraps
from inspect import Signature, signature
from types import GenericAlias
from typing import Annotated, TypeAliasType, cast, get_args, get_origin

from anyio import CancelScope
from fastapi import BackgroundTasks
from starlette.concurrency import iterate_in_threadpool, run_in_threadpool
from starlette.requests import HTTPConnection
from starlette.responses import StreamingResponse

from fastsprout.core.depends.scope import (
    separate_cache,
    stream_invocation_scope,
)
from fastsprout.core.depends.stream.worker import (
    RetentionScope,
    defer_stream_exit,
    isolate_stream,
)
from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.iterable import stream_source
from fastsprout.core.types.protocols.ables import ACloseable
from fastsprout.interfaces.common.implementation.contract import (
    publish_signature,
)

from .request_scope import (
    protect_generator,
    response_exits,
    stream_exits,
    track_body_start,
)

__all__ = [
    "response_endpoint",
    "response_resources",
    "stream_endpoint",
    "stream_resources",
]

stream_background: ContextVar[BackgroundTasks] = ContextVar(
    "rest_stream_background"
)
inline_response: ContextVar[bool] = ContextVar(
    "rest_inline_response", default=False
)
STREAM_FINISHED = object()


async def response_resources(
    connection: HTTPConnection,
) -> AsyncGenerator[None, None]:
    if connection.scope["type"] != "http":
        yield
        return
    async with shielded_resources() as exits:
        await exits.enter_async_context(stream_invocation_scope())
        await exits.enter_async_context(response_exits())
        version = connection.scope.get("asgi", {}).get("spec_version", "2.0")
        token = inline_response.set(
            tuple(map(int, version.split("."))) >= (2, 4)
        )
        try:
            with separate_cache():
                yield
        finally:
            inline_response.reset(token)


@asynccontextmanager
async def shielded_resources() -> AsyncGenerator[AsyncExitStack, None]:
    exits = AsyncExitStack()
    with CancelScope() as scope:
        try:
            yield exits
        except BaseException as error:
            scope.shield = True
            if await exits.__aexit__(type(error), error, error.__traceback__):
                return
            raise
        else:
            scope.shield = True
            await exits.aclose()


def response_endpoint(
    call: Callable[..., Awaitable[object]],
) -> Callable[..., Awaitable[object]]:
    @wraps(call)
    async def dispatch(**values: object) -> object:
        result = await call(**values)
        if isinstance(result, StreamingResponse):
            retain_body(result)
        return result

    publish_signature(dispatch, signature(call))
    return dispatch


def retain_body(response: StreamingResponse) -> None:
    source = response.body_iterator
    exits = stream_exits.get()
    if isinstance(source, AsyncGenerator):
        if not inline_response.get():
            protect_generator(response, source)
        exits.push_async_callback(source.aclose)
    elif isinstance(source, AsyncIterator):
        started = track_body_start(source, exits)
        response.body_iterator = response_body_items(source, started)
        exits.push_async_callback(response.body_iterator.aclose)
    else:
        if not isinstance(source, ReusableBody):
            source = ReusableBody(source)
            response.body_iterator = source
        source.prepare(exits)


class ReusableBody[T]:
    def __init__(self, source: AsyncIterable[T]) -> None:
        self.source = source
        self.started: ContextVar[list[bool]] = ContextVar("rest_body_started")

    def prepare(self, exits: AsyncExitStack) -> None:
        if isinstance(self.source, ACloseable):
            token = self.started.set(track_body_start(self.source, exits))
            exits.callback(self.started.reset, token)

    def __aiter__(self) -> AsyncIterator[T]:
        if (exits := stream_exits.get(None)) is None:
            return aiter(self.source)
        iterator = response_body_items(self.source, self.started.get([False]))
        exits.push_async_callback(iterator.aclose)
        return iterator


@isolate_stream
async def response_body[T](
    source: AsyncIterable[T],
    started: list[bool],
) -> AsyncGenerator[object, None]:
    async with AsyncExitStack() as exits:
        iterator = await enter_body(source, exits)
        started[0] = True
        async for item in iterator:
            yield item
        yield STREAM_FINISHED


async def response_body_items[T](
    source: AsyncIterable[T],
    started: list[bool],
) -> AsyncGenerator[T, None]:
    inline = inline_response.get()
    if inline:
        iterator = await enter_body(source, stream_exits.get())
        started[0] = True
    else:
        iterator = await stream_exits.get().enter_async_context(
            response_stream(response_body(source, started))
        )
    async for item in iterator:
        if not inline and item is STREAM_FINISHED:
            break
        yield cast(T, item)


async def enter_body[T](
    source: AsyncIterable[T], exits: AsyncExitStack
) -> AsyncIterator[T]:
    iterator = aiter(source)
    if iterator is not source and isinstance(source, ACloseable):
        await exits.enter_async_context(aclosing(source))
    if isinstance(iterator, AsyncGenerator):
        await exits.enter_async_context(stream_source(iterator))
    elif isinstance(iterator, ACloseable):
        await exits.enter_async_context(aclosing(iterator))
    return iterator


async def stream_resources(
    background: BackgroundTasks,
) -> AsyncGenerator[None, None]:
    token = stream_background.set(background)
    try:
        async with response_exits():
            yield
    finally:
        stream_background.reset(token)


@isolate_stream
async def response_items(
    call: Callable[..., Awaitable[object]], /, **values: object
) -> AsyncGenerator[object, None]:
    async with stream_invocation_scope(), AsyncExitStack() as exits:
        background = stream_background.get()
        response = stream_exits.get()

        def begin() -> Callable[[], AsyncExitStack | None]:
            count = len(background.tasks)
            return lambda: response if len(background.tasks) > count else None

        token = defer_stream_exit.set(RetentionScope(begin))
        exits.callback(defer_stream_exit.reset, token)
        source = await stream_items(await call(**values), exits)
        async for item in source:
            yield item
        # Keep task-bound dependencies open until the response is complete.
        yield STREAM_FINISHED


@asynccontextmanager
async def response_stream(
    iterator: AsyncGenerator[object, None],
    completed: list[bool] | None = None,
) -> AsyncGenerator[AsyncGenerator[object, None], None]:
    try:
        yield iterator
    except BaseException as error:
        with CancelScope(shield=True):
            try:
                await iterator.athrow(error)
            except StopAsyncIteration:
                return
        raise
    else:
        if completed and completed[0]:
            with CancelScope(shield=True), suppress(StopAsyncIteration):
                await anext(iterator)
    finally:
        with CancelScope(shield=True):
            await iterator.aclose()


def stream_signature(call: Callable[..., object], item: object) -> Signature:
    native = signature(call)
    annotation = native.return_annotation
    if get_origin(annotation) is Annotated:
        annotation = get_args(annotation)[0]
    if (
        isinstance(get_origin(annotation) or annotation, TypeAliasType)
        and item is not Signature.empty
    ):
        return native.replace(
            return_annotation=GenericAlias(AsyncIterator, item)
        )
    return native


def stream_endpoint(
    call: Callable[..., Awaitable[object]],
    item: object,
) -> Callable[..., AsyncGenerator[object, None]]:
    @wraps(call)
    async def dispatch(**values: object) -> AsyncGenerator[object, None]:
        completed = [False]
        iterator = await stream_exits.get().enter_async_context(
            response_stream(response_items(call, **values), completed)
        )
        async for item in iterator:
            if item is STREAM_FINISHED:
                completed[0] = True
                break
            yield item

    publish_signature(dispatch, stream_signature(call, item))
    return dispatch


async def stream_items(
    result: object, exits: AsyncExitStack
) -> AsyncIterator[object]:
    if isinstance(result, AsyncIterable):
        return await exits.enter_async_context(stream_source(result))
    if isinstance(result, Iterator):
        if callable(close := getattr(result, "close", None)):
            exits.push_async_callback(run_in_threadpool, close)
        return iterate_in_threadpool(result)
    raise FastSproutError(
        f"Expected an iterator from REST stream, got {type(result).__qualname__}"
    )
