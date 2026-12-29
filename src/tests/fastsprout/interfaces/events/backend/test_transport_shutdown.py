"""Shutdown waits for received events, not unacknowledged publications."""

import asyncio

from fastsprout.interfaces.events import EventState

from .test_transport_inheritance import ParentEvent, Transport


async def test_drain_waits_only_for_messages_received_here() -> None:
    # given
    broker = Transport()
    entered = asyncio.Event()
    release = asyncio.Event()

    async def handle(event: ParentEvent) -> None:
        entered.set()
        await release.wait()

    broker.subscribe(ParentEvent, handle)
    await broker.dispatch(EventState(ParentEvent()))
    await broker.dispatch(EventState(ParentEvent()))

    async def receive() -> None:
        await broker.receivers[ParentEvent](broker.messages[0])

    # when
    async with asyncio.timeout(3), asyncio.TaskGroup() as group:
        group.create_task(receive())
        await entered.wait()
        draining = group.create_task(broker.drain())
        await asyncio.sleep(0)
        assert not draining.done()
        release.set()

    # then
    assert draining.done()
    await broker.stop()
