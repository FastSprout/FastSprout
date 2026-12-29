"""Start subscribers before HTTP traffic and drain them before module cleanup."""

import asyncio
from collections.abc import Iterable
from typing import cast

import pytest

from fastsprout.boot import Boot
from fastsprout.core import Depends, FastSproutError
from fastsprout.core.event import EventPublishable
from fastsprout.interfaces.common import (
    BoundAction,
    Messaging,
    ModuleSelection,
    Network,
)
from fastsprout.interfaces.events import Event, EventBus, Events, sub
from fastsprout.interfaces.events.backend.async_queue import AsyncQueueBroker
from fastsprout.interfaces.events.backend.protocols import Brokerable
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestREST


class OrderEvent(Event):
    quantity: int


class Queue(AsyncQueueBroker):
    def __init__(self) -> None:
        super().__init__()
        self.ready = asyncio.Event()
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.closing = asyncio.Event()
        self.log: list[str] = []

    async def start(self) -> None:
        assert len(self.handlers) == 1
        self.log.append("start")
        self.ready.set()

    async def drain(self) -> None:
        self.closing.set()
        await super().drain()

    async def stop(self) -> None:
        self.log.append("stop")
        await super().stop()


@sub(OrderEvent)
async def record(event: OrderEvent, bus: EventBus = Depends()) -> None:
    queue = cast(Queue, bus.brokers[0])
    queue.entered.set()
    await queue.release.wait()
    queue.log.append(str(event.quantity))


@rest.post()
async def submit(
    request: OrderEvent, publisher: EventPublishable = Depends()
) -> OrderEvent:
    await publisher.publish(request)
    return request


class TestMessaging:
    async def test_shared_bus_and_drain(self) -> None:
        # given
        queue = Queue()
        network = Network(REST())
        messaging = Messaging(Events(lambda: EventBus(queue)))
        boot = Boot(
            network, messaging, modules=(Module.from_namespace(__name__),)
        )

        async def send() -> None:
            async with TestREST(network.asgi(boot)) as client:
                assert queue.ready.is_set()
                response = await client.post(
                    "/api/test-messaging/v0/submit", json={"quantity": 3}
                )
                assert response.status_code == 200
                await queue.entered.wait()

        # when
        async with asyncio.timeout(30), asyncio.TaskGroup() as group:
            group.create_task(send())
            try:
                await queue.closing.wait()
                assert queue.log == ["start"]
            finally:
                queue.release.set()

        # then
        assert queue.log == ["start", "3", "stop"]

    async def test_standalone_cancellation(self) -> None:
        # given
        queue = Queue()
        messaging = Messaging(Events(lambda: EventBus(queue)))
        messaging.include(Module.from_namespace(__name__))
        task = asyncio.create_task(Boot(messaging).run())

        # when
        await asyncio.wait_for(queue.ready.wait(), 3)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        # then
        assert queue.log == ["start", "stop"]

    async def test_failed_connection_rolls_back(self) -> None:
        # given
        class Failed(Queue):
            async def start(self) -> None:
                raise OSError("offline")

        first, second = Queue(), Failed()
        messaging = Messaging(Events(lambda: EventBus(first, second)))
        boot = Boot(messaging, modules=(Module.from_namespace(__name__),))

        # when
        with pytest.raises(OSError, match="offline"):
            await boot.run()

        # then
        assert first.log == ["start", "stop"]
        assert second.log == ["stop"]

    async def test_rejects_unmanaged_broker(self) -> None:
        messaging = Messaging(
            Events(lambda: EventBus(cast(Brokerable, object())))
        )
        with pytest.raises(FastSproutError, match="start, drain and stop"):
            await Boot(
                messaging, modules=(Module.from_namespace(__name__),)
            ).run()

    async def test_competing_buses(self) -> None:
        boot = Boot(
            Messaging(Events()),
            Messaging(Events()),
            modules=(Module.from_namespace(__name__),),
        )
        with pytest.raises(FastSproutError, match="Only one Messaging"):
            await boot.run()

    async def test_finite_command_owns_worker_lifetime(self) -> None:
        # given
        queue = Queue()

        class Command(ModuleSelection):
            async def run_actions(
                self, actions: Iterable[BoundAction], /
            ) -> None:
                assert queue.ready.is_set()

        messaging = Messaging(Events(lambda: EventBus(queue)))
        messaging.include(Module.from_namespace(__name__))
        boot = Boot(Command(), messaging)

        # when
        async with asyncio.timeout(3):
            await boot.run()

        # then
        assert queue.log == ["start", "stop"]

    async def test_nested_delivery_during_drain(self) -> None:
        # given
        queue = Queue()
        bus = EventBus(queue)

        async def handle(event: OrderEvent) -> None:
            if event.quantity == 1:
                await queue.closing.wait()
                await bus.publish(OrderEvent(quantity=2))
            else:
                queue.entered.set()
                await queue.release.wait()
                queue.log.append("delivered")

        bus.subscribe(OrderEvent, handle)

        # when
        await queue.start()
        try:
            async with asyncio.timeout(3), asyncio.TaskGroup() as group:
                await bus.publish(OrderEvent(quantity=1))
                group.create_task(self.release_handler(queue))
                await queue.drain()

                # then
                assert queue.log == ["start", "delivered"]
        finally:
            await queue.stop()

    @staticmethod
    async def release_handler(queue: Queue) -> None:
        await queue.entered.wait()
        await asyncio.sleep(0)
        queue.release.set()

    async def test_all_brokers_drain_before_disconnect(self) -> None:
        # given
        first, second = Queue(), Queue()
        bus = EventBus(first, second)

        async def publish(event: OrderEvent) -> None:
            if event.quantity == 1:
                await second.closing.wait()
                first.log.append(f"publish after {second.log[-1]}")
                await bus.publish(OrderEvent(quantity=2))

        async def receive(event: OrderEvent) -> None:
            if event.quantity == 2:
                second.entered.set()
                await second.release.wait()
                second.log.append("delivered")

        first.subscribe(OrderEvent, publish)
        second.subscribe(OrderEvent, receive)

        # when
        async with asyncio.timeout(3), asyncio.TaskGroup() as group:
            async with Events(lambda: bus).session().subscribe(()):
                await bus.publish(OrderEvent(quantity=1))
                group.create_task(self.release_handler(second))

        # then
        assert first.log == ["start", "publish after start", "stop"]
        assert second.log == ["start", "delivered", "stop"]
