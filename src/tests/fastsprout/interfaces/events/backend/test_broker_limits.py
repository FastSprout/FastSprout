"""Bound completed event history and optional concurrent delivery."""

import asyncio

import pytest

from fastsprout.core import FastSproutError
from fastsprout.interfaces.events import EventState
from fastsprout.interfaces.events.backend.async_queue import AsyncQueueBroker
from fastsprout.interfaces.events.consts import EventHistory

from .base_test_broker import MessageEvent


@pytest.mark.parametrize(
    ("history", "retained", "after_stop"),
    [(0, 0, 0), (2, 2, 2), ("session", 3, 0), ("unlimited", 3, 3)],
)
async def test_history_modes(
    history: EventHistory, retained: int, after_stop: int
) -> None:
    # given
    broker = AsyncQueueBroker(history=history)
    states = [EventState(MessageEvent(value=n)) for n in range(3)]

    # when
    for state in states:
        await broker.dispatch(state)
    await broker.queue.join()
    before = [await broker.get(state.event) for state in states]
    await broker.stop()
    after = [await broker.get(state.event) for state in states]

    # then
    assert sum(state is not None for state in before) == retained
    assert sum(state is not None for state in after) == after_stop
    assert before[3 - retained :] == states[3 - retained :]


async def test_default_history_keeps_latest_thousand() -> None:
    # given
    broker = AsyncQueueBroker()
    states = [EventState(MessageEvent(value=n)) for n in range(1001)]

    # when
    for state in states:
        await broker.dispatch(state)
    await broker.queue.join()

    # then
    assert await broker.get(states[0].event) is None
    assert await broker.get(states[1].event) is states[1]
    assert await broker.get(states[-1].event) is states[-1]
    await broker.stop()


async def test_semaphore_limits_delivery_and_shutdown_releases_queue() -> None:
    # given
    semaphore = asyncio.Semaphore(1)
    broker = AsyncQueueBroker(semaphore=semaphore, history=0)
    entered = asyncio.Event()
    release = asyncio.Event()
    calls: list[int] = []

    async def handler(event: MessageEvent) -> None:
        calls.append(event.value)
        entered.set()
        await release.wait()

    broker.subscribe(MessageEvent, handler)
    states = [EventState(MessageEvent(value=n)) for n in range(3)]
    for state in states:
        await broker.dispatch(state)

    # when
    async with asyncio.timeout(2):
        await entered.wait()
        await asyncio.sleep(0)
        assert await broker.get(states[0].event) is states[0]
        assert len(calls) == 1
        await broker.stop()
        await broker.queue.join()

    # then
    assert len(calls) == 1
    assert semaphore.locked() is False
    assert all(not state.result[1] for state in states)
    assert [await broker.get(state.event) for state in states] == [None] * 3


@pytest.mark.parametrize("history", [-1, True, "invalid"])
def test_invalid_history_raises_framework_error(history: EventHistory) -> None:
    # then
    with pytest.raises(FastSproutError, match="Invalid event history"):
        AsyncQueueBroker(history=history)


async def test_republished_event_keeps_its_new_history_entry() -> None:
    # given
    broker = AsyncQueueBroker(history=1)
    state = EventState(MessageEvent(value=7))
    await broker.dispatch(state)
    await broker.queue.join()

    # when
    retracted = await broker.retract(state)
    await broker.dispatch(state)
    await broker.queue.join()
    retained = await broker.get(state.event)
    await broker.stop()

    # then
    assert retracted
    assert retained is state


async def test_retracted_pending_event_can_be_published_again() -> None:
    # given
    broker = AsyncQueueBroker(history=1)
    state = EventState(MessageEvent(value=7))
    await broker.dispatch(state)
    await asyncio.sleep(0)

    # when
    retracted = await broker.retract(state)
    await broker.dispatch(state)
    await broker.queue.join()
    retained = await broker.get(state.event)
    await broker.stop()

    # then
    assert retracted
    assert retained is state


async def test_retracted_queued_event_releases_all_permits_on_stop() -> None:
    # given
    semaphore = asyncio.Semaphore(2)
    broker = AsyncQueueBroker(semaphore=semaphore)
    entered = asyncio.Event()
    waiting = asyncio.Event()

    async def handler(event: MessageEvent) -> None:
        entered.set()
        await waiting.wait()

    broker.subscribe(MessageEvent, handler)
    state = EventState(MessageEvent(value=7))
    await broker.dispatch(state)
    assert await broker.retract(state)
    await broker.dispatch(state)

    # when
    async with asyncio.timeout(2):
        await entered.wait()
        await broker.stop()
    await semaphore.acquire()

    # then
    assert not semaphore.locked()
    semaphore.release()


async def test_event_can_be_republished_without_history() -> None:
    # given
    broker = AsyncQueueBroker(history=0)
    received: list[int] = []

    async def handler(event: MessageEvent) -> None:
        received.append(event.value)

    broker.subscribe(MessageEvent, handler)
    state = EventState(MessageEvent(value=7))

    # when
    async with asyncio.timeout(2):
        for _ in range(2):
            await broker.dispatch(state)
            await broker.queue.join()
        await broker.stop()

    # then
    assert received == [7, 7]
