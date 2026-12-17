"""Manage resources owned by one module activation."""

from asyncio import CancelledError
from contextlib import (
    AbstractAsyncContextManager,
    AbstractContextManager,
    AsyncExitStack,
    ExitStack,
)
from types import TracebackType

from fastsprout.core.depends.scope import InvocationResources
from fastsprout.core.exceptions import FastSproutError

__all__ = ["ModuleResources"]


class ModuleResources(InvocationResources):
    ready = False
    closed = False

    def __init__(self, *, suppress_errors: bool) -> None:
        super().__init__()
        self.suppress_errors = suppress_errors

    def can_suppress(self, error: BaseException | None) -> bool:
        return (
            self.ready
            and self.suppress_errors
            and not isinstance(error, CancelledError)
            and not (
                isinstance(error, BaseExceptionGroup)
                and error.subgroup(CancelledError) is not None
            )
        )

    def check_open(self) -> None:
        if self.closed:
            raise FastSproutError(
                "Cannot acquire a resource after its module has closed"
            )

    async def enter_async_context[T](
        self, cm: AbstractAsyncContextManager[T]
    ) -> T:
        self.check_open()
        stack = AsyncExitStack()
        value = await stack.enter_async_context(cm)
        try:
            self.check_open()
        except FastSproutError as error:
            await stack.__aexit__(type(error), error, error.__traceback__)
            raise

        async def close(
            exc_type: type[BaseException] | None,
            exc: BaseException | None,
            traceback: TracebackType | None,
        ) -> bool | None:
            suppressed = await stack.__aexit__(exc_type, exc, traceback)
            return suppressed and self.can_suppress(exc)

        self.push_async_exit(close)
        return value

    def enter_context[T](self, cm: AbstractContextManager[T]) -> T:
        self.check_open()
        stack = ExitStack()
        value = stack.enter_context(cm)

        def close(
            exc_type: type[BaseException] | None,
            exc: BaseException | None,
            traceback: TracebackType | None,
        ) -> bool | None:
            suppressed = stack.__exit__(exc_type, exc, traceback)
            return suppressed and self.can_suppress(exc)

        self.push(close)
        return value
