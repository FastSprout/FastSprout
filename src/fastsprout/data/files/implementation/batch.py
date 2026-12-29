"""Keep participating clients alive through the outermost file context."""

from asyncio import Task, current_task
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from contextvars import ContextVar
from uuid import uuid4

from anyio import CancelScope

from fastsprout.core.exceptions import FastSproutRuntimeError

from ..protocols import TransactionalBackendable
from .journal import publish, recover
from .transaction import FileTransaction

__all__ = ["file_batch", "recover_batch"]


class FileBatch:
    def __init__(self) -> None:
        self.owner: Task[object] | None = current_task()
        self.token: str = uuid4().hex
        self.clients: AsyncExitStack = AsyncExitStack()
        self.stores: dict[str, FileTransaction] = {}
        self.failed = False

    def join(self, backend: TransactionalBackendable) -> FileTransaction:
        return self.stores.setdefault(
            backend.identity, FileTransaction(backend, self.token)
        )

    async def finish(self, success: bool) -> None:
        dirty = [
            tx for tx in self.stores.values() if tx.changes or tx.directories
        ]
        for tx in self.stores.values():
            tx.closed = True
        try:
            if success and self.failed:
                raise FastSproutRuntimeError("A nested file context failed")
            if success and dirty:
                await publish(dirty)
        finally:
            await self.cleanup()

    async def cleanup(self) -> None:
        for tx in self.stores.values():
            for path in tx.scratch:
                await tx.storage.remove(path)


current_batch: ContextVar[FileBatch | None] = ContextVar(
    "dataf_batch", default=None
)


@asynccontextmanager
async def file_batch() -> AsyncIterator[FileBatch]:
    parent = current_batch.get()
    if parent is not None and parent.owner is current_task():
        try:
            yield parent
        except BaseException:
            parent.failed = True
            raise
        return

    batch = FileBatch()
    token = current_batch.set(batch)
    success = False
    try:
        async with batch.clients:
            try:
                yield batch
                success = True
            finally:
                with CancelScope(shield=True):
                    await batch.finish(success)
    finally:
        current_batch.reset(token)


async def recover_batch() -> None:
    batch = current_batch.get()
    if batch is None or any(
        tx.versions or tx.directories for tx in batch.stores.values()
    ):
        raise FastSproutRuntimeError("Recovery requires a fresh file context")
    await recover(list(batch.stores.values()))
