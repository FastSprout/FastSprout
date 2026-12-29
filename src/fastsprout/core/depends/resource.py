"""Use an async generator as a dependency or an explicit context."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from types import TracebackType

from fastsprout.core.exceptions import FastSproutRuntimeError

from .injector import inject_depends
from .marker import FastSproutDepends

__all__ = ["ContextDependency"]


class ContextDependency[T](FastSproutDepends, AbstractAsyncContextManager[T]):
    """Open a fresh resource for each invocation of the dependency."""

    def __init__(self, provider: Callable[..., AsyncIterator[T]]) -> None:
        super().__init__(dependency=provider)
        self.provider = provider
        self.context: AbstractAsyncContextManager[T] | None = None

    async def __aenter__(self) -> T:
        bound = await inject_depends.ainject(self.provider, (), {})
        if self.context is not None:
            raise FastSproutRuntimeError(
                "This resource context is already open"
            )
        self.context = asynccontextmanager(self.provider)(
            *bound.args, **bound.kwargs
        )
        try:
            return await self.context.__aenter__()
        except BaseException:
            self.context = None
            raise

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        if self.context is None:
            raise FastSproutRuntimeError("This resource context is not open")
        try:
            return await self.context.__aexit__(exc_type, exc, traceback)
        finally:
            self.context = None
