import asyncio
from functools import partial
from uuid import UUID

from fastsprout.interfaces.events.consts import (
    DEFAULT_EVENT_HISTORY,
    EventHistory,
)
from fastsprout.interfaces.events.event import Eventable, EventState

from .in_memory_broker import InMemoryBroker

__all__ = ["AsyncQueueBroker"]


class AsyncQueueBroker(InMemoryBroker):
    """Schedule concurrent event delivery through a local asyncio queue."""

    def __init__(
        self,
        queue: asyncio.Queue[UUID] | None = None,
        *,
        semaphore: asyncio.Semaphore | None = None,
        history: EventHistory = DEFAULT_EVENT_HISTORY,
    ) -> None:
        super().__init__(history=history)
        self.queue: asyncio.Queue[UUID] = (
            asyncio.Queue[UUID]() if queue is None else queue
        )
        self.consumer: asyncio.Task[None] | None = None
        self.semaphore = semaphore

    async def dispatch[E: Eventable](self, event_state: EventState[E]) -> None:
        self.prepare(event_state)
        if self.consumer is None or self.consumer.done():
            self.consumer = asyncio.create_task(self.consume())
        try:
            await self.queue.put(event_state.event.__event_id__)
        except BaseException:
            await self.retract(event_state)
            raise

    async def consume(self) -> None:
        while True:
            event_id = await self.queue.get()
            processing = self.processing.get(event_id)
            if processing is not None and not processing.done():
                self.queue.task_done()
                continue
            try:
                if self.semaphore is not None:
                    await self.semaphore.acquire()
            except BaseException:
                self.queue.task_done()
                raise
            task = asyncio.create_task(self.deliver(event_id))
            self.processing[event_id] = task
            task.add_done_callback(partial(self.complete, event_id))

    def complete(self, event_id: UUID, task: asyncio.Task[None]) -> None:
        if self.processing.get(event_id) is task:
            self.processing.pop(event_id)
        self.queue.task_done()
        if self.semaphore is not None:
            self.semaphore.release()

    async def stop(self) -> None:
        if self.consumer is not None:
            self.consumer.cancel()
            await asyncio.gather(self.consumer, return_exceptions=True)
            self.consumer = None
        await super().stop()
        while not self.queue.empty():
            self.queue.get_nowait()
            self.queue.task_done()
