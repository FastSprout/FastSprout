"""Close a module's dependency resources and suspended streams."""

from collections.abc import Awaitable, Callable, Iterator
from contextlib import AsyncExitStack, contextmanager
from types import TracebackType
from typing import TYPE_CHECKING

from fastsprout.core.exceptions import FastSproutError

if TYPE_CHECKING:
    from .injector import DependencyInjector

__all__ = ["ModuleProvider"]


type StreamClose = Callable[[BaseException | None], Awaitable[None]]


class ModuleProvider:
    def __init__(self, injector: "DependencyInjector") -> None:
        self.injector: DependencyInjector | None = injector
        self.streams: dict[StreamClose, None] = {}
        self.closing: AsyncExitStack | None = None

    def __call__(self) -> "DependencyInjector":
        if self.injector is None:
            raise FastSproutError("Module activation is closed")
        return self.injector

    def close(self) -> None:
        self.closing = None
        self.injector = None

    @contextmanager
    def suspend(self, close: StreamClose) -> Iterator[None]:
        self.streams[close] = None
        if (stack := self.closing) is not None:

            async def close_late(
                exc_type: type[BaseException] | None,
                error: BaseException | None,
                traceback: TracebackType | None,
            ) -> None:
                await self.close_suspended(close, error)

            stack.push_async_exit(close_late)
        try:
            yield
        finally:
            self.streams.pop(close, None)

    def close_streams_on_exit(
        self, stack: AsyncExitStack, error: BaseException | None
    ) -> None:
        self.closing = stack
        stack.push_async_callback(self.close_streams, error)

    async def close_streams(self, error: BaseException | None) -> None:
        stack = AsyncExitStack()
        for close in tuple(self.streams):
            stack.push_async_callback(self.close_suspended, close, error)
        await stack.__aexit__(
            None if error is None else type(error),
            error,
            None if error is None else error.__traceback__,
        )

    async def close_suspended(
        self, close: StreamClose, error: BaseException | None
    ) -> None:
        if close in self.streams:
            del self.streams[close]
            await close(error)
