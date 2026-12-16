"""Resume and close a stream in a single asyncio task."""

from asyncio import (
    FIRST_COMPLETED,
    CancelledError,
    Future,
    Queue,
    Task,
    create_task,
    current_task,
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
    AsyncExitStack,
    aclosing,
    asynccontextmanager,
    contextmanager,
    nullcontext,
)
from contextvars import Context, ContextVar, copy_context
from functools import partial, wraps

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.iterable import resolve_any_iterable
from fastsprout.core.types.protocols.ables import ACloseable

from ..providers import ModuleProvider, current_provider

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


type StreamExit = Callable[[], AsyncExitStack | None]
type StreamRetention = Callable[[], StreamExit | None]


class RetentionScope:
    def __init__(self, begin: StreamRetention) -> None:
        self.begin = begin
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
    if parent is None:
        yield
        return
    async with AsyncExitStack() as exits:

        def begin() -> StreamExit | None:
            retain = parent.begin()
            return (
                None
                if retain is None
                else (lambda: exits if retain() is not None else None)
            )

        token = defer_stream_exit.set(RetentionScope(begin))
        try:
            yield
        finally:
            defer_stream_exit.reset(token)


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
    def __init__(self, iterator: AsyncGenerator[T, None]) -> None:
        self.iterator = iterator
        self.context: Context = copy_context()
        self.closed: bool = False
        self.commands: Queue[Callable[[], Awaitable[bool]] | None] = Queue(1)
        self.task: Task[None] = create_task(
            self.consume(active_scope()), context=self.context
        )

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


def isolate_stream[**P, T](
    function: Callable[P, AsyncGenerator[T | StreamEnd, None]],
) -> Callable[P, AsyncGenerator[T, None]]:
    @wraps(function)
    async def iterate(
        *args: P.args, **kwargs: P.kwargs
    ) -> AsyncGenerator[T, None]:
        iterator = function(*args, **kwargs)
        retain = stream_retention()
        stream = InvocationStream(iterator)
        retained = False
        step = partial(iterator.asend, None)
        try:
            with ignore_exhaustion():
                while not isinstance(
                    item := await stream.resume(step), StreamEnd
                ):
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
                retained = await retain_stream(retain, stream)
        finally:
            if not retained:
                await stream.close()

    return iterate
