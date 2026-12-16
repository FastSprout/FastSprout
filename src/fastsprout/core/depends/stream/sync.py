"""Keep synchronous generators within their owning module lifecycle."""

from _thread import LockType
from asyncio import CancelledError, to_thread
from collections.abc import Callable, Generator
from contextlib import AbstractContextManager, nullcontext
from contextvars import Context
from functools import partial
from threading import Lock
from typing import TYPE_CHECKING

from fastsprout.core.exceptions import FastSproutError

from ..providers import ModuleProvider

if TYPE_CHECKING:
    from ..injector import DependencyInjector

__all__ = ["SyncInvocationStream"]


class SyncInvocationStream[T, S, R]:
    def __init__(
        self,
        source: Generator[T, S, R],
        context: Context,
        provider: Callable[[], "DependencyInjector"] | None,
    ) -> None:
        self.source = source
        self.context = context
        self.provider = provider
        self.closed: bool = False
        self.lock: LockType = Lock()

    def finish(self, error: BaseException | None) -> None:
        try:
            if error is not None:
                self.source.throw(error)
        except StopIteration:
            pass
        except BaseException as failure:
            if failure is not error:
                raise
        finally:
            self.source.close()

    async def shutdown(self, error: BaseException | None) -> None:
        self.closed = True
        await to_thread(self.finish_safely, error)

    def finish_safely(self, error: BaseException | None) -> None:
        with self.lock:
            self.context.run(self.finish, error)

    def check_open(self) -> None:
        if self.closed:
            raise FastSproutError("Module activation is closed")
        if self.provider is not None:
            self.provider()

    def suspended(self) -> AbstractContextManager[None]:
        return (
            self.provider.suspend(self.shutdown)
            if isinstance(self.provider, ModuleProvider)
            else nullcontext()
        )

    def close(self) -> None:
        if not self.closed:
            with self.lock:
                self.context.run(self.source.close)

    def iterate(self) -> Generator[T, S, R]:
        with self.suspended():
            return (yield from self.consume())

    def consume(self) -> Generator[T, S, R]:
        step: Callable[[], T] = partial(next, self.source)
        try:
            while True:
                self.check_open()
                try:
                    with self.lock:
                        item = self.context.run(step)
                except StopIteration as finished:
                    return finished.value
                self.check_open()
                try:
                    sent = yield item
                except (Exception, BaseExceptionGroup, CancelledError) as error:
                    step = partial(self.source.throw, error)
                else:
                    step = partial(self.source.send, sent)
        finally:
            self.close()
