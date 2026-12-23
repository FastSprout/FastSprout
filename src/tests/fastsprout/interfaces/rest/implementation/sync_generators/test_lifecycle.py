import asyncio
import threading
from collections.abc import Callable, Generator, Iterator

import pytest

from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_sync_generator_cannot_start_after_module_closes() -> None:
    @rest.query
    def stream_values() -> Iterator[int]:
        yield 1

    class Public(Facade):
        values: Callable[[], Iterator[int]] = stream_values

    async with Module(Public) as facade:
        result = facade.values()

    with pytest.raises(FastSproutError, match="closed"):
        next(result)


@pytest.mark.asyncio
async def test_module_closes_suspended_sync_generator() -> None:
    events: list[str] = []

    @rest.query
    def stream_values() -> Iterator[int]:
        try:
            yield 1
            yield 2
        finally:
            events.append("closed")

    class Public(Facade):
        values: Callable[[], Iterator[int]] = stream_values

    async with Module(Public) as facade:
        result = facade.values()
        assert next(result) == 1

    assert events == ["closed"]
    with pytest.raises(FastSproutError, match="closed"):
        next(result)


@pytest.mark.asyncio
async def test_sync_generator_closes_early() -> None:
    events: list[str] = []

    @rest.query
    def stream_values() -> Generator[int, None, None]:
        try:
            yield 1
            yield 2
        finally:
            events.append("closed")

    class Public(Facade):
        values: Callable[[], Generator[int, None, None]] = stream_values

    async with Module(Public) as facade:
        result = facade.values()
        assert next(result) == 1
        result.close()
        assert events == ["closed"]

    assert events == ["closed"]


@pytest.mark.asyncio
async def test_module_waits_for_executing_sync_generator() -> None:
    started = threading.Event()
    release = threading.Event()
    closed = threading.Event()

    @rest.query
    def stream_values() -> Iterator[int]:
        try:
            started.set()
            release.wait()
            yield 1
        finally:
            closed.set()

    class Public(Facade):
        values: Callable[[], Iterator[int]] = stream_values

    async with Module(Public) as facade:
        result = facade.values()
        worker = asyncio.create_task(asyncio.to_thread(next, result))
        assert await asyncio.to_thread(started.wait, 1)
        asyncio.get_running_loop().call_later(0.05, release.set)

    try:
        assert closed.is_set()
        with pytest.raises(FastSproutError, match="closed"):
            await worker
    finally:
        release.set()
        if not worker.done():
            await worker


@pytest.mark.asyncio
async def test_module_failure_reaches_suspended_sync_generator() -> None:
    events: list[str] = []

    @rest.query
    def stream_values() -> Iterator[int]:
        try:
            yield 1
        except ValueError:
            events.append("failed")
        finally:
            events.append("closed")

    class Public(Facade):
        values: Callable[[], Iterator[int]] = stream_values

    with pytest.raises(ValueError, match="failure"):
        async with Module(Public) as facade:
            result = facade.values()
            assert next(result) == 1
            raise ValueError("failure")

    assert events == ["failed", "closed"]


@pytest.mark.asyncio
@pytest.mark.parametrize("replace", [False, True])
async def test_sync_generator_shutdown_preserves_cleanup_errors(
    replace: bool,
) -> None:
    @rest.query
    def stream_values() -> Iterator[int]:
        try:
            yield 1
        except ValueError:
            if replace:
                raise RuntimeError("cleanup") from None
            raise

    class Public(Facade):
        values: Callable[[], Iterator[int]] = stream_values

    expected = RuntimeError if replace else ValueError
    with pytest.raises(expected):
        async with Module(Public) as facade:
            result = facade.values()
            assert next(result) == 1
            raise ValueError("failure")


@pytest.mark.asyncio
async def test_sync_generator_preserves_send_throw_and_return() -> None:
    @rest.query
    def stream_values() -> Generator[int, int, str]:
        value = yield 1
        try:
            yield value
        except ValueError:
            yield 3
        return "done"

    class Public(Facade):
        values: Callable[[], Generator[int, int, str]] = stream_values

    async with Module(Public) as facade:
        result = facade.values()
        assert next(result) == 1
        assert result.send(2) == 2
        assert result.throw(ValueError("retry")) == 3
        with pytest.raises(StopIteration) as finished:
            next(result)
        assert finished.value.value == "done"
