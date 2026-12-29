"""Local binary file access through AnyIO."""

import os
import shutil
import stat
from collections.abc import AsyncIterator, Awaitable, Callable, Generator
from contextlib import asynccontextmanager, closing
from pathlib import Path
from tempfile import NamedTemporaryFile

from anyio import CancelScope, TemporaryDirectory, to_thread, wrap_file
from anyio import Path as AsyncPath

from fastsprout.core.exceptions import (
    FastSproutRuntimeError,
    FastSproutValueError,
)

from ..consts import FILE_PREFIX
from ..exceptions import DataFileNotFoundError
from ..protocols import FileReadable, FileStoreable, FileWritable, StrOrPath
from .operations import FileReader, path_text, relative_path
from .transaction import copy_content

__all__ = ["LocalFiles"]


def scan(directory: AsyncPath) -> Generator[tuple[str, bool]]:
    with os.scandir(directory) as children:
        for child in children:
            if child.is_dir(follow_symlinks=False):
                yield child.name, True
            elif child.is_file(follow_symlinks=False):
                yield child.name, False


def claim_lock(destination: Path, token: bytes) -> None:
    with NamedTemporaryFile(dir=destination.parent, prefix=FILE_PREFIX) as lock:
        lock.write(token)
        lock.flush()
        os.link(lock.name, destination)


def replace_copy(origin: Path, destination: Path) -> None:
    with NamedTemporaryFile(
        dir=destination.parent, prefix=FILE_PREFIX, delete=False
    ) as pending:
        path = Path(pending.name)
    try:
        shutil.copyfile(origin, path)
        path.replace(destination)
    finally:
        path.unlink(missing_ok=True)


class LocalFiles:
    """Store files under a local directory."""

    def __init__(self, root: StrOrPath) -> None:
        self.root: AsyncPath = AsyncPath(Path(path_text(root)).resolve())

    @staticmethod
    @asynccontextmanager
    async def temporary_file(
        name: str, read: Callable[[int], Awaitable[bytes]], size: int | None
    ) -> AsyncIterator[Path]:
        """Keep a streamed file in its own directory for the caller's scope."""
        async with TemporaryDirectory() as directory:
            async with LocalFiles(directory).writer(
                relative_path(name)
            ) as writer:
                await copy_content(FileReader(read, size), writer)
            yield Path(directory) / name

    async def locate(self, path: str) -> AsyncPath:
        destination = await (self.root / path).resolve()
        if not destination.is_relative_to(self.root):
            raise FastSproutValueError(f"Path {path!r} leaves the file root")
        if destination != self.root / path:
            raise FastSproutValueError(f"Path {path!r} follows a symlink")
        return destination

    @asynccontextmanager
    async def reader(self, path: str) -> AsyncIterator[FileReadable]:
        destination = await self.locate(path)
        try:
            file = await destination.open("rb")
        except FileNotFoundError as error:
            raise DataFileNotFoundError(path) from error
        try:
            size = await to_thread.run_sync(os.fstat, file.wrapped.fileno())
            yield FileReader(file.read, size.st_size)
        finally:
            with CancelScope(shield=True):
                await file.aclose()

    @asynccontextmanager
    async def writer(self, path: str) -> AsyncIterator[FileWritable]:
        destination = await self.locate(path)
        await destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = await to_thread.run_sync(
            lambda: NamedTemporaryFile(
                dir=destination.parent, prefix=FILE_PREFIX, delete=False
            )
        )
        pending = AsyncPath(temporary.name)
        try:
            file = wrap_file(temporary)
            try:
                yield file
            finally:
                with CancelScope(shield=True):
                    await file.aclose()
            await pending.replace(destination)
        finally:
            with CancelScope(shield=True):
                await pending.unlink(missing_ok=True)

    @property
    def identity(self) -> str:
        return f"local:{self.root}"

    async def claim(self, path: str, token: bytes) -> None:
        destination = await self.locate(path)
        try:
            await to_thread.run_sync(claim_lock, Path(destination), token)
        except FileExistsError as error:
            raise FastSproutRuntimeError(
                "A file transaction is already publishing"
            ) from error

    async def revision(self, path: str) -> str | None:
        location = await self.locate(path)
        try:
            info = await location.stat()
        except (FileNotFoundError, NotADirectoryError):
            return None
        if not stat.S_ISREG(info.st_mode):
            return None
        return f"{info.st_dev}:{info.st_ino}:{info.st_mtime_ns}:{info.st_size}"

    async def rmdir(self, path: str) -> None:
        await (await self.locate(path)).rmdir()

    async def copy_from(
        self, storage: FileStoreable, source: str, target: str
    ) -> bool:
        if not isinstance(storage, LocalFiles):
            return False
        origin = await storage.locate(source)
        destination = await self.locate(target)
        await destination.parent.mkdir(exist_ok=True, parents=True)
        try:
            await to_thread.run_sync(
                replace_copy, Path(origin), Path(destination)
            )
        except FileNotFoundError as error:
            raise DataFileNotFoundError(source) from error
        return True

    async def is_file(self, path: str) -> bool:
        return await (await self.locate(path)).is_file()

    async def same_file(self, source: str, destination: str) -> bool:
        first = await self.locate(source)
        second = await self.locate(destination)
        try:
            return await first.samefile(second)
        except FileNotFoundError:
            return first == second

    async def is_dir(self, path: str) -> bool:
        return await (await self.locate(path)).is_dir()

    async def mkdir(self, path: str) -> None:
        directory = await self.locate(path)
        await directory.mkdir(parents=True, exist_ok=True)

    async def remove(self, path: str) -> None:
        await (await self.locate(path)).unlink(missing_ok=True)

    async def entries(self, path: str) -> AsyncIterator[tuple[str, bool]]:
        directory = await self.locate(path)

        try:
            with closing(scan(directory)) as children:
                while item := await to_thread.run_sync(next, children, None):
                    yield item
        except (FileNotFoundError, NotADirectoryError) as error:
            raise DataFileNotFoundError(path) from error

    @asynccontextmanager
    async def tempdir(self, parent: str = ".") -> AsyncIterator[str]:
        root = await self.locate(parent)
        await root.mkdir(parents=True, exist_ok=True)
        async with TemporaryDirectory(dir=str(root)) as directory:
            yield Path(directory).name
