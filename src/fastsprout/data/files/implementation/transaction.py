"""Private writes and directory views for one participant in a file batch."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import PurePosixPath
from uuid import uuid4

from fastsprout.core.exceptions import (
    FastSproutRuntimeError,
    FastSproutValueError,
)
from fastsprout.core.types.iterable import stream_source

from ..consts import FILE_PREFIX, LOCK_KEY
from ..exceptions import DataFileNotFoundError
from ..protocols import (
    FileReadable,
    FileStoreable,
    FileWritable,
    NativeCopyable,
    TransactionalBackendable,
)

__all__ = ["FileTransaction", "copy_content", "transfer"]


async def transfer(
    storage: FileStoreable, source: str, output: FileStoreable, target: str
) -> None:
    if isinstance(output, NativeCopyable) and await output.copy_from(
        storage, source, target
    ):
        return
    async with (
        storage.reader(source) as reader,
        output.writer(target) as writer,
    ):
        await copy_content(reader, writer)


async def copy_content(reader: FileReadable, writer: FileWritable) -> None:
    count = 0
    async for chunk in reader:
        if await writer.write(chunk) != len(chunk):
            raise FastSproutRuntimeError("Incomplete destination write")
        count += len(chunk)
    if reader.size is not None and count != reader.size:
        raise FastSproutRuntimeError("Incomplete source read")


class FileTransaction:
    """Track staged keys and the revisions first observed by this context."""

    def __init__(self, storage: TransactionalBackendable, token: str) -> None:
        self.storage = storage
        self.token = token
        self.changes: dict[str, str | None] = {}
        self.versions: dict[str, str | None] = {}
        self.directories: set[str] = set()
        self.scratch: set[str] = set()
        self.closed = False

    def allocate(self) -> str:
        key = f"{FILE_PREFIX}{self.token}-{uuid4().hex}"
        self.scratch.add(key)
        return key

    async def check(self, path: str) -> None:
        if self.closed:
            raise FastSproutRuntimeError("The file transaction is closed")
        if await self.storage.is_file(LOCK_KEY):
            raise FastSproutRuntimeError(
                "File storage is publishing or needs recovery"
            )

    async def observe(self, path: str) -> None:
        await self.check(path)
        if path not in self.versions:
            self.versions[path] = await self.storage.revision(path)

    async def current(self, path: str) -> str:
        await self.observe(path)
        value = self.changes.get(path, path)
        if value is None:
            raise DataFileNotFoundError(path)
        return value

    async def same_file(self, source: str, destination: str) -> bool:
        return await self.storage.same_file(source, destination)

    async def is_file(self, path: str) -> bool:
        await self.observe(path)
        return self.changes.get(path, self.versions[path]) is not None

    @asynccontextmanager
    async def reader(self, path: str) -> AsyncIterator[FileReadable]:
        async with self.storage.reader(await self.current(path)) as file:
            yield file

    @asynccontextmanager
    async def writer(self, path: str) -> AsyncIterator[FileWritable]:
        await self.observe(path)
        staged = self.allocate()
        async with self.storage.writer(staged) as target:
            yield target
        self.record(path, staged)

    def record(self, path: str, staged: str) -> None:
        self.changes[path] = staged
        self.directories.update(
            str(item) for item in PurePosixPath(path).parents if item.parts
        )

    async def copy_from(
        self, storage: FileStoreable, source: str, target: str
    ) -> bool:
        if (
            not isinstance(storage, FileTransaction)
            or storage.token != self.token
        ):
            raise FastSproutRuntimeError(
                "Open both file views in the same context"
            )
        if (
            f"{storage.storage.identity}/{source}"
            == f"{self.storage.identity}/{target}"
        ):
            raise FastSproutValueError("Source and destination must differ")
        await self.observe(target)
        current = await storage.current(source)
        staged = self.allocate()
        await transfer(storage.storage, current, self.storage, staged)
        self.record(target, staged)
        return True

    async def remove(self, path: str) -> None:
        await self.observe(path)
        self.changes[path] = None

    async def is_dir(self, path: str) -> bool:
        await self.check(path)
        return path in self.directories or await self.storage.is_dir(path)

    async def mkdir(self, path: str) -> None:
        await self.check(path)
        self.directories.add(path)
        self.directories.update(
            str(item) for item in PurePosixPath(path).parents if item.parts
        )

    async def entries(self, path: str) -> AsyncIterator[tuple[str, bool]]:
        await self.check(path)
        parent = PurePosixPath(path)
        pending = {
            PurePosixPath(key).name: False
            for key, value in self.changes.items()
            if value is not None and PurePosixPath(key).parent == parent
        }
        pending.update(
            {
                PurePosixPath(key).name: True
                for key in self.directories
                if PurePosixPath(key).parent == parent
            }
        )
        if path not in self.directories or await self.storage.is_dir(path):
            async with stream_source(self.storage.entries(path)) as entries:
                async for name, directory in entries:
                    key = str(parent / name)
                    if (
                        name.startswith(FILE_PREFIX)
                        or self.changes.get(key, key) is None
                    ):
                        continue
                    pending.pop(name, None)
                    yield name, directory
        for name in sorted(pending):
            yield name, pending[name]

    @asynccontextmanager
    async def tempdir(self, parent: str = ".") -> AsyncIterator[str]:
        await self.check(parent)
        async with self.storage.tempdir(parent) as name:
            prefix = str(PurePosixPath(parent) / name)
            try:
                yield name
            finally:
                for data in (self.changes, self.versions, self.directories):
                    for key in list(data):
                        if key == prefix or key.startswith(prefix + "/"):
                            if isinstance(data, set):
                                data.discard(key)
                            else:
                                del data[key]
