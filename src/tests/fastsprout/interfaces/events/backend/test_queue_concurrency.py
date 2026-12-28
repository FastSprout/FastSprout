"""Optional concurrency limits for local event delivery."""

import asyncio

import pytest

from fastsprout.interfaces.events import EventState
from fastsprout.interfaces.events.backend.async_queue import AsyncQueueBroker

from .base_test_broker import MessageEvent


async def test_semaphore_limits_delivery_and_is_released_on_stop() -> None:
    # given
    semaphore = asyncio.Semaphore(1)
    broker = AsyncQueueBroker(semaphore=semaphore)
    first_started = asyncio.Event()
    second_started = asyncio.Event()
    release = asyncio.Event()

    async def handler(event: MessageEvent) -> None:
        (first_started if event.value == 0 else second_started).set()
        await release.wait()

    broker.subscribe(MessageEvent, handler)

    # when
    async with asyncio.timeout(2):
        try:
            await broker.dispatch(EventState(MessageEvent(value=0)))
            await broker.dispatch(EventState(MessageEvent(value=1)))
            await first_started.wait()
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(second_started.wait(), timeout=0.05)
        finally:
            await broker.stop()
        await broker.queue.join()

    # then
    assert not second_started.is_set()
    assert not semaphore.locked()
