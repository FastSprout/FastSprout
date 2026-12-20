import asyncio
from collections.abc import AsyncGenerator
from contextlib import aclosing
from functools import wraps

import pytest

from fastsprout.core import Context, Depends, FastSproutError, Schema, dataclass
from fastsprout.core.depends.invocation import (
    stream_dependencies,
    with_dependencies,
)
from fastsprout.core.depends.stream.worker import InvocationStream


async def test_outer_decorator_runs_before_stream_dependencies() -> None:
    events: list[str] = []

    async def resource() -> AsyncGenerator[int, None]:
        events.append("open")
        try:
            yield 1
        finally:
            events.append("close")

    @stream_dependencies
    async def read(value: int = Depends(resource)) -> AsyncGenerator[int, None]:
        yield value

    @wraps(read)
    async def decorated() -> AsyncGenerator[int, None]:
        events.append("decorator")
        async for value in read():
            yield value

    assert [value async for value in stream_dependencies(decorated)()] == [1]
    assert events == ["decorator", "open", "close"]


async def test_outer_decorator_can_declare_its_own_dependency() -> None:
    def resource() -> int:
        return 2

    @stream_dependencies
    async def read(value: int = Depends(resource)) -> AsyncGenerator[int, None]:
        yield value

    @wraps(read)
    async def decorated(
        value: int = Depends(resource),
    ) -> AsyncGenerator[int, None]:
        async for result in read(value):
            yield result

    assert [value async for value in stream_dependencies(decorated)()] == [2]


async def test_stream_reads_on_demand_and_closes_in_its_worker() -> None:
    tasks: list[asyncio.Task[object] | None] = []
    steps: list[int] = []

    async def resource() -> AsyncGenerator[int, None]:
        tasks.append(asyncio.current_task())
        try:
            yield 1
        finally:
            tasks.append(asyncio.current_task())

    @stream_dependencies
    async def read(value: int = Depends(resource)) -> AsyncGenerator[int, None]:
        for item in (value, value + 1):
            tasks.append(asyncio.current_task())
            steps.append(item)
            yield item

    async with aclosing(read()) as stream:
        assert tasks == []
        assert await anext(stream) == 1
        assert steps == [1]
        assert await anext(stream) == 2

    assert len(tasks) == 4
    assert tasks[0] is not asyncio.current_task()
    assert all(task is tasks[0] for task in tasks)


@pytest.mark.parametrize("suppress_cancellation", [False, True])
async def test_cancelled_stream_read_waits_for_worker_cleanup(
    suppress_cancellation: bool,
) -> None:
    reading = asyncio.Event()
    closed = asyncio.Event()

    async def resource() -> AsyncGenerator[int, None]:
        try:
            yield 1
        finally:
            closed.set()

    @stream_dependencies
    async def read(value: int = Depends(resource)) -> AsyncGenerator[int, None]:
        reading.set()
        try:
            await asyncio.Future[None]()
        except asyncio.CancelledError:
            if not suppress_cancellation:
                raise
        yield value

    async with aclosing(read()) as stream:
        consumer = asyncio.ensure_future(anext(stream))
        await reading.wait()
        consumer.cancel()
        with pytest.raises(asyncio.CancelledError):
            await consumer
        assert closed.is_set()


async def test_cancellation_wins_even_if_the_worker_finished_the_read() -> None:
    closed = asyncio.Event()
    consumer: asyncio.Future[int]

    @stream_dependencies
    async def read() -> AsyncGenerator[int, None]:
        try:
            asyncio.get_running_loop().call_soon(consumer.cancel)
            yield 1
        finally:
            closed.set()

    async with aclosing(read()) as stream:
        consumer = asyncio.ensure_future(anext(stream))
        with pytest.raises(asyncio.CancelledError):
            await consumer
        assert closed.is_set()


async def test_returned_stream_keeps_data_but_not_the_callers_lease() -> None:
    @dataclass
    class Request(Schema):
        identifier: int = 42

    @dataclass
    class Lease(Schema):
        open: bool = True

    @dataclass
    class Session(Schema):
        lease: Lease

    async def lease() -> AsyncGenerator[Lease, None]:
        value = Lease()
        try:
            yield value
        finally:
            value.open = False

    def session(value: Lease = Depends(lease)) -> Session:
        return Session(lease=value)

    request_context = Context()
    request_provider = Context(Request)
    session_context = Context(session)

    @stream_dependencies
    async def read(
        request: Request = request_context, state: Session = session_context
    ) -> AsyncGenerator[tuple[Request, Session], None]:
        yield request, state
        yield request, state

    @with_dependencies
    async def start(
        caller_lease: Lease = Depends(lease),
        request: Request = request_provider,
        state: Session = session_context,
    ) -> tuple[AsyncGenerator[tuple[Request, Session], None], Lease, Lease]:
        stream = read()
        data, first = await anext(stream)
        assert data is request
        assert state.lease is caller_lease
        assert first.lease is not caller_lease
        return stream, caller_lease, first.lease

    stream, caller_lease, stream_lease = await start()
    async with aclosing(stream):
        assert not caller_lease.open
        assert stream_lease.open
        assert (await anext(stream))[1].lease is stream_lease

    assert not stream_lease.open


async def test_stopped_stream_worker_rejects_a_read_without_waiting() -> None:
    async def values() -> AsyncGenerator[int, None]:
        yield 1

    source = values()
    worker = InvocationStream(source)
    await worker.close()
    with pytest.raises(FastSproutError, match="Stream worker has closed"):
        await worker.run(source.__anext__)


async def test_worker_closes_when_iterator_handles_the_error() -> None:
    events: list[str] = []

    async def values() -> AsyncGenerator[int, None]:
        try:
            yield 1
        except FastSproutError:
            events.append("handled")
        finally:
            events.append("closed")

    source = values()
    worker = InvocationStream(source)
    assert await worker.resume(source.__anext__) == 1
    await worker.close(FastSproutError("stopped"))
    assert events == ["handled", "closed"]


async def test_finishing_a_closed_stream_keeps_the_error() -> None:
    # given
    closed: list[str] = []

    async def values() -> AsyncGenerator[int, None]:
        try:
            yield 1
        finally:
            closed.append("resource released")

    source = values()
    worker = InvocationStream(source)
    await worker.resume(source.__anext__)
    failure = FastSproutError("response failed")

    # when
    await worker.close()
    suppressed = await worker.finish(failure)

    # then
    assert closed == ["resource released"]
    assert not suppressed
