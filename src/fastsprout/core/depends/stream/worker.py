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
from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Awaitable,
    Callable,
    Iterator,
)
from contextlib import (
    AbstractContextManager,
    aclosing,
    asynccontextmanager,
    contextmanager,
    nullcontext,
)
from contextvars import Context, copy_context
from functools import partial, wraps

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.iterable import resolve_any_iterable
from fastsprout.core.types.protocols.ables import ACloseable

from ..providers import ModuleProvider, current_provider
from .retention import (
    ChildExit,
    RetentionScope,
    StreamExit,
    active_scope,
    defer_stream_exit,
    stream_children,
)

__all__ = [
    "STREAM_SOURCE",
    "STREAM_WRAPPER",
    "InvocationStream",
    "RetentionScope",
    "StreamEnd",
    "close_stream_iterator",
    "defer_stream_exit",
    "isolate_stream",
    "stream_children",
]

STREAM_SOURCE = "__fastsprout_stream_source__"
STREAM_WRAPPER = "__fastsprout_stream_wrapper__"


class StreamEnd:
    """Iteration is finished, but its dependency scope is still open."""


@asynccontextmanager
async def close_stream_iterator[T](
    source: AsyncIterable[T],
) -> AsyncIterator[AsyncIterator[T]]:
    iterator = (
        aiter(source)
        if isinstance(source, AsyncIterable)
        else resolve_any_iterable(source)
    )
    async with (
        aclosing(iterator)
        if isinstance(iterator, AsyncGenerator)
        or isinstance(iterator, ACloseable)
        else nullcontext()
    ):
        yield iterator


def stream_retention() -> StreamExit | None:
    scope = active_scope()
    return scope.begin() if scope is not None else None


class InvocationStream[T]:
    def __init__(
        self, iterator: AsyncGenerator[T, None], captured: Context | None = None
    ) -> None:
        self.iterator = iterator
        self.context: Context = copy_context()
        if captured is not None:
            for variable, value in captured.items():
                self.context.run(variable.set, value)
        self.closed: bool = False
        self.commands: Queue[Callable[[], Awaitable[bool]] | None] = Queue(1)
        parent = active_scope()
        self.siblings: dict[ChildExit, None] | None = (
            parent.children if parent is not None else None
        )
        self.task: Task[None] = create_task(
            self.consume(parent), context=self.context
        )
        if self.siblings is not None:
            self.siblings[self.exit] = None

    async def exit(
        self, exc_type: object, error: BaseException | None, traceback: object
    ) -> None:
        await self.close(error)

    async def consume(self, retention: RetentionScope | None) -> None:
        if retention is not None:
            defer_stream_exit.set(RetentionScope(retention.begin))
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
        if self.siblings is not None:
            self.siblings.pop(self.exit, None)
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

    async def resume(self, step: Callable[[], Awaitable[T]]) -> T:
        self.check_open()
        return await self.run(step)

    async def finish(self, error: BaseException | None) -> bool:
        try:
            if not self.closed:
                step = (
                    self.iterator.__anext__
                    if error is None
                    else partial(self.iterator.athrow, error)
                )
                await self.run(step)
        except StopAsyncIteration:
            return error is not None
        finally:
            await self.close()
        return False


async def retain_stream[T](
    retain: StreamExit | None, stream: InvocationStream[T]
) -> bool:
    if retain is None or (exits := retain()) is None:
        await stream.finish(None)
        return False
    exits.enter_context(stream.suspended())

    @exits.push_async_exit
    async def finish(
        exc_type: object, error: BaseException | None, traceback: object
    ) -> bool:
        return await stream.finish(error)

    return True


@contextmanager
def ignore_exhaustion() -> Iterator[None]:
    try:
        yield
    except StopAsyncIteration:
        # suppress() can rebuild an exception group even with no matching member.
        return


async def iterate_captured_stream[T](
    function: Callable[[], AsyncGenerator[T | StreamEnd, None]],
    captured: Context,
) -> AsyncGenerator[T, None]:
    iterator = function()
    retain = stream_retention()
    stream = InvocationStream(iterator, captured)
    retained = False
    step = partial(iterator.asend, None)
    try:
        with ignore_exhaustion():
            while not isinstance(item := await stream.resume(step), StreamEnd):
                with stream.suspended():
                    try:
                        sent = yield item
                        step = partial(iterator.asend, sent)
                    except (
                        Exception,
                        BaseExceptionGroup,
                        CancelledError,
                    ) as error:
                        step = partial(iterator.athrow, error)
            retained = await retain_stream(retain, stream)
    finally:
        if not retained:
            await stream.close()


def isolate_stream[**P, T](
    function: Callable[P, AsyncGenerator[T | StreamEnd, None]],
    *,
    capture: Callable[[], Context] = Context,
) -> Callable[P, AsyncGenerator[T, None]]:
    @wraps(function)
    def iterate(*args: P.args, **kwargs: P.kwargs) -> AsyncGenerator[T, None]:
        return iterate_captured_stream(
            partial(function, *args, **kwargs), capture()
        )

    return iterate
