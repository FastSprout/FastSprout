"""Resume and close a stream in a single asyncio task."""

from asyncio import (
    FIRST_COMPLETED,
    CancelledError,
    Future,
    Queue,
    Task,
    create_task,
    get_running_loop,
    wait,
)
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AbstractContextManager, nullcontext
from contextvars import Context, copy_context
from functools import partial, wraps

from fastsprout.core.exceptions import FastSproutError

from .providers import ModuleProvider, current_provider

__all__ = ["InvocationStream", "isolate_stream"]


class InvocationStream[T]:
    def __init__(self, iterator: AsyncGenerator[T, None]) -> None:
        self.iterator = iterator
        self.context: Context = copy_context()
        self.closed: bool = False
        self.commands: Queue[Callable[[], Awaitable[bool]] | None] = Queue(1)
        self.task: Task[None] = create_task(
            self.consume(), context=self.context
        )

    async def consume(self) -> None:
        try:
            while (command := await self.commands.get()) is not None:
                if not await command():
                    return
        finally:
            await self.iterator.aclose()

    async def run[R](self, step: Callable[[], Awaitable[R]]) -> R:
        result: Future[R] = get_running_loop().create_future()

        if not self.task.done():
            self.commands.put_nowait(partial(self.execute, step, result))
        return await self.receive(result)

    @staticmethod
    async def execute[R](
        step: Callable[[], Awaitable[R]], result: Future[R]
    ) -> bool:
        try:
            value = await step()
        except BaseException as error:
            if result.cancelled():
                raise
            result.set_exception(error)
        else:
            if result.cancelled():
                return False
            result.set_result(value)
        return True

    async def receive[R](self, result: Future[R]) -> R:
        try:
            await wait((result, self.task), return_when=FIRST_COMPLETED)
        except CancelledError:
            if not result.cancel():
                result.exception()
            self.task.cancel()
            await self.task
            raise
        if result.done():
            return result.result()
        await self.task
        raise FastSproutError("Stream worker has closed")

    def suspended(self) -> AbstractContextManager[None]:
        provider = self.context.get(current_provider)
        return (
            provider.suspend(self.close)
            if isinstance(provider, ModuleProvider)
            else nullcontext()
        )

    async def close(self, error: BaseException | None = None) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            if error is not None:
                await self.throw(error)
        finally:
            if not self.task.done():
                self.commands.put_nowait(None)
                await self.task

    async def throw(self, error: BaseException) -> None:
        try:
            await self.run(partial(self.iterator.athrow, error))
        except StopAsyncIteration:
            pass
        except BaseException as failure:
            if failure is not error:
                raise

    def check_open(self) -> None:
        if self.closed:
            raise FastSproutError("Module activation is closed")


def isolate_stream[**P, T](
    function: Callable[P, AsyncGenerator[T, None]],
) -> Callable[P, AsyncGenerator[T, None]]:
    @wraps(function)
    async def iterate(
        *args: P.args, **kwargs: P.kwargs
    ) -> AsyncGenerator[T, None]:
        iterator = function(*args, **kwargs)
        stream = InvocationStream(iterator)
        step = partial(iterator.asend, None)
        try:
            while True:
                stream.check_open()
                try:
                    item = await stream.run(step)
                except StopAsyncIteration:
                    return
                step = partial(iterator.asend, None)
                with stream.suspended():
                    try:
                        yield item
                    except (
                        Exception,
                        BaseExceptionGroup,
                        CancelledError,
                    ) as error:
                        step = partial(iterator.athrow, error)
        finally:
            await stream.close()

    return iterate
