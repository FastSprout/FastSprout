"""Track nested streams within an invocation."""

from asyncio import Task, current_task
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from contextvars import ContextVar
from types import TracebackType

__all__ = [
    "ChildExit",
    "RetentionScope",
    "StreamExit",
    "active_scope",
    "defer_stream_exit",
    "stream_children",
]

type StreamExit = Callable[[], AsyncExitStack | None]
type StreamRetention = Callable[[], StreamExit | None]
type ChildExit = Callable[
    [object, BaseException | None, object], Awaitable[None]
]


class RetentionScope:
    def __init__(
        self,
        begin: StreamRetention,
        children: dict[ChildExit, None] | None = None,
    ) -> None:
        self.begin = begin
        self.children = children
        self.owner: Task[object] | None = current_task()


defer_stream_exit: ContextVar[RetentionScope | None] = ContextVar(
    "defer_stream_exit", default=None
)


def active_scope() -> RetentionScope | None:
    scope = defer_stream_exit.get()
    return (
        scope if scope is not None and scope.owner is current_task() else None
    )


@asynccontextmanager
async def stream_children() -> AsyncIterator[None]:
    parent = active_scope()
    async with AsyncExitStack() as exits:
        children: dict[ChildExit, None] = {}

        @exits.push_async_exit
        async def close_children(
            exc_type: type[BaseException] | None,
            error: BaseException | None,
            traceback: TracebackType | None,
        ) -> bool | None:
            stack = AsyncExitStack()
            for child in tuple(children):
                stack.push_async_exit(child)
            return await stack.__aexit__(exc_type, error, traceback)

        def begin() -> StreamExit | None:
            retain = parent.begin() if parent is not None else None
            return (
                None
                if retain is None
                else (lambda: exits if retain() is not None else None)
            )

        token = defer_stream_exit.set(RetentionScope(begin, children))
        try:
            yield
        finally:
            defer_stream_exit.reset(token)
