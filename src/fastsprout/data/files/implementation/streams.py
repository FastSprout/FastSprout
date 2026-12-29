"""Lazy directory listings built on the Data value stream."""

from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path, PurePosixPath
from typing import Self

from fastsprout.core.types.iterable import stream_source
from fastsprout.core.types.protocols.ables import AwaitGenerator
from fastsprout.data.streams.implementation import SimpleAsyncValueStream
from fastsprout.data.streams.protocols import AsyncValueStreamable
from fastsprout.data.types import PredicateCallable
from fastsprout.data.utils.callable import resolve_any_callable

from ..protocols import (
    FileBackendable,
    FileListingable,
    FileTargetable,
    FileTransactionable,
    StrOrPath,
    WalkEntry,
)
from .operations import path_text

__all__ = ["DirectoryWalk", "FileNames"]


class FileNames[T: str | Path](SimpleAsyncValueStream[T], FileListingable[T]):
    def __init__(
        self,
        files: FileTransactionable,
        parent: Path,
        entries: AsyncValueStreamable[tuple[str, bool]],
        convert: Callable[[str], T],
    ) -> None:
        self.files = files
        self.parent = parent
        self.entries = entries
        self.convert = convert

        async def names() -> AsyncIterator[T]:
            async with stream_source(entries) as source:
                async for name, _ in source:
                    yield convert(name)

        super().__init__(names())

    def select(self, entries: AsyncValueStreamable[tuple[str, bool]]) -> Self:
        return type(self)(self.files, self.parent, entries, self.convert)

    def filter(self, predicate: PredicateCallable[T]) -> Self:
        matches: Callable[[T], Awaitable[bool]] = resolve_any_callable(
            predicate
        )

        async def keep(entry: tuple[str, bool]) -> bool:
            return await matches(self.convert(entry[0]))

        return self.select(self.entries.filter(keep))

    def take(self, n: int) -> Self:
        return self.select(self.entries.take(n))

    def drop(self, n: int) -> Self:
        return self.select(self.entries.drop(n))

    async def for_files(
        self, action: Callable[[Path], Awaitable[None]]
    ) -> None:
        async with stream_source(self.entries) as entries:
            async for name, is_dir in entries:
                if not is_dir:
                    await action(self.parent / name)

    async def copy(
        self, destination: StrOrPath, *, to: FileTargetable | None = None
    ) -> None:
        """Copy each selected file into the destination directory."""
        target = Path(path_text(destination))
        await self.for_files(
            lambda path: self.files.copy(path, target / path.name, to=to)
        )

    async def move(
        self, destination: StrOrPath, *, to: FileTargetable | None = None
    ) -> None:
        """Move each selected file into the destination directory."""
        target = Path(path_text(destination))
        await self.for_files(
            lambda path: self.files.move(path, target / path.name, to=to)
        )

    async def remove(self) -> None:
        """Delete selected files without descending into directories."""
        await self.for_files(self.files.remove)

    def __await__(self) -> AwaitGenerator[list[T]]:
        async def collect() -> list[T]:
            names = await self.to_list()
            names.sort(key=str)
            return names

        return collect().__await__()


class DirectoryWalk(SimpleAsyncValueStream[WalkEntry]):
    def __init__(self, backend: FileBackendable, root: str, path: str) -> None:
        async def walk() -> AsyncIterator[WalkEntry]:
            pending = [PurePosixPath(".")]
            while pending:
                current = pending.pop()
                directories: list[str] = []
                files: list[str] = []
                async for name, is_dir in backend.entries(
                    (root / current).as_posix()
                ):
                    (directories if is_dir else files).append(name)
                directories.sort()
                pending.extend(current / name for name in reversed(directories))
                yield (path / current).as_posix(), directories, sorted(files)

        super().__init__(walk())

    def __await__(self) -> AwaitGenerator[list[WalkEntry]]:
        return self.to_list().__await__()
