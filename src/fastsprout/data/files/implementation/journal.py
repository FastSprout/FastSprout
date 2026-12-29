"""Publish prepared files behind per-store fences and a single undo record."""

from uuid import UUID

from fastsprout.core import BaseSchema
from fastsprout.core.exceptions import (
    FastSproutRuntimeError,
    FastSproutValueError,
)

from ..consts import FILE_PREFIX, LOCK_KEY
from ..protocols import TransactionalBackendable
from .operations import relative_path
from .transaction import FileTransaction, transfer

__all__ = ["publish", "recover"]


class LockSchema(BaseSchema):
    token: UUID
    leader: str

    @property
    def journal(self) -> str:
        return f"{FILE_PREFIX}{self.token.hex}-undo"


class BackupSchema(BaseSchema):
    files: dict[str, str | None]
    directories: list[str]


class JournalSchema(BaseSchema):
    backups: dict[str, BackupSchema]


async def read(storage: TransactionalBackendable, key: str) -> bytes:
    async with storage.reader(key) as reader:
        return await reader.read()


async def prepare(tx: FileTransaction) -> BackupSchema:
    storage = tx.storage
    for path, version in tx.versions.items():
        if await storage.revision(path) != version:
            raise FastSproutRuntimeError(f"Concurrent file change at {path!r}")
    directories = await new_directories(tx)
    return BackupSchema(files=await backup_files(tx), directories=directories)


async def backup_files(tx: FileTransaction) -> dict[str, str | None]:
    storage = tx.storage
    backups: dict[str, str | None] = {}
    for path in tx.changes:
        if await storage.is_dir(path):
            raise FastSproutValueError(
                f"Expected a file at {path!r}, found a directory"
            )
        if tx.versions[path] is None:
            backups[path] = None
        else:
            original = tx.allocate()
            await transfer(storage, path, storage, original)
            backups[path] = original
    return backups


async def new_directories(tx: FileTransaction) -> list[str]:
    storage = tx.storage
    directories = [
        path
        for path in sorted(tx.directories)
        if not await storage.is_dir(path)
    ]
    for directory in directories:
        if directory in tx.changes or await storage.is_file(directory):
            raise FastSproutValueError(
                f"Expected a directory at {directory!r}, found a file"
            )
    return directories


async def write_changes(tx: FileTransaction, backup: BackupSchema) -> None:
    for directory in backup.directories:
        await tx.storage.mkdir(directory)
    for key, staged in tx.changes.items():
        if staged is not None:
            await transfer(tx.storage, staged, tx.storage, key)


async def apply(stores: list[FileTransaction], journal: JournalSchema) -> None:
    for tx in stores:
        await write_changes(tx, journal.backups[tx.storage.identity])
    # A move can span two stores. Finish every destination before any deletion.
    for tx in stores:
        for key, staged in tx.changes.items():
            if staged is None and tx.versions[key] is not None:
                await tx.storage.remove(key)


async def restore(
    storage: TransactionalBackendable, backup: BackupSchema, token: str
) -> None:
    for path, original in backup.files.items():
        key = relative_path(path)
        if key.startswith(FILE_PREFIX):
            raise FastSproutValueError("Invalid journal destination")
        if original is None:
            await storage.remove(key)
        elif original.startswith(f"{FILE_PREFIX}{token}-"):
            await transfer(storage, relative_path(original), storage, key)
        else:
            raise FastSproutValueError("Invalid journal backup")
    await undo_directories(storage, backup)


async def undo_directories(
    storage: TransactionalBackendable, backup: BackupSchema
) -> None:
    for path in reversed(backup.directories):
        key = relative_path(path)
        if key.startswith(FILE_PREFIX):
            raise FastSproutValueError("Invalid journal directory")
        if await storage.is_dir(key):
            await storage.rmdir(key)


def check_destinations(stores: list[FileTransaction]) -> None:
    paths: set[str] = set()
    for tx in stores:
        for path in tx.changes:
            location = f"{tx.storage.identity}/{path}"
            if location in paths:
                raise FastSproutValueError(
                    f"Overlapping file destinations at {path!r}"
                )
            paths.add(location)


async def publish(stores: list[FileTransaction]) -> None:
    check_destinations(stores)
    leader = stores[0].storage
    lock = LockSchema(token=UUID(stores[0].token), leader=leader.identity)
    claimed: dict[str, TransactionalBackendable] = {}
    pending = False
    try:
        for tx in stores:
            await tx.storage.claim(LOCK_KEY, lock.model_dump_json().encode())
            claimed[tx.storage.identity] = tx.storage
        journal = JournalSchema(
            backups={tx.storage.identity: await prepare(tx) for tx in stores}
        )
        async with leader.writer(lock.journal) as writer:
            await writer.write(journal.model_dump_json().encode())
        pending = True
        try:
            await apply(stores, journal)
        except BaseException:
            await undo(journal, claimed, lock)
            pending = False
            raise
        # Removing the coordinator's undo record is the commit decision.
        await leader.remove(lock.journal)
        pending = False
    finally:
        await release(stores, claimed, pending)


async def release(
    stores: list[FileTransaction],
    claimed: dict[str, TransactionalBackendable],
    pending: bool,
) -> None:
    if pending:
        # Keep backups and fences until recovery can finish.
        for tx in stores:
            tx.scratch.clear()
    else:
        for storage in reversed(claimed.values()):
            await storage.remove(LOCK_KEY)


async def undo(
    journal: JournalSchema,
    locked: dict[str, TransactionalBackendable],
    lock: LockSchema,
) -> None:
    if journal.backups.keys() != locked.keys():
        raise FastSproutRuntimeError(
            "Open every transaction participant for recovery"
        )
    for identity, storage in locked.items():
        await restore(storage, journal.backups[identity], lock.token.hex)
    await locked[lock.leader].remove(lock.journal)


async def find_lock(locked: dict[str, TransactionalBackendable]) -> LockSchema:
    locks = [
        LockSchema.model_validate_json(await read(storage, LOCK_KEY))
        for storage in locked.values()
    ]
    lock = locks[0]
    if any(item != lock for item in locks):
        raise FastSproutRuntimeError(
            "Different file transactions require separate recovery"
        )
    if lock.leader not in locked:
        raise FastSproutRuntimeError(
            "Open the coordinator storage for recovery"
        )
    return lock


async def clean(storage: TransactionalBackendable, lock: LockSchema) -> None:
    async for name, directory in storage.entries("."):
        if not directory and name.startswith(f"{FILE_PREFIX}{lock.token.hex}-"):
            await storage.remove(name)
    await storage.remove(LOCK_KEY)


async def recover(stores: list[FileTransaction]) -> None:
    """Recover only after the previous writer has stopped, with its stores open."""
    locked = {
        tx.storage.identity: tx.storage
        for tx in stores
        if await tx.storage.is_file(LOCK_KEY)
    }
    if not locked:
        return
    lock = await find_lock(locked)
    leader = locked[lock.leader]
    if await leader.is_file(lock.journal):
        journal = JournalSchema.model_validate_json(
            await read(leader, lock.journal)
        )
        await undo(journal, locked, lock)
    for storage in sorted(locked.values(), key=lambda item: item is leader):
        await clean(storage, lock)
