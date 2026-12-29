"""Common routing and iteration for file backends."""

import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import PurePath, PurePosixPath
from typing import Literal, overload

from fastsprout.core.exceptions import (
    FastSproutRuntimeError,
    FastSproutValueError,
)

from ..consts import FILE_PREFIX, READ_CHUNK_SIZE
from ..exceptions import DataFileNotFoundError
from ..protocols import (
    FileReadable,
    FileStoreable,
    FileTargetable,
    FileWritable,
    StrOrPath,
)
from .transaction import FileTransaction, transfer

__all__ = [
    "FileOperations",
    "FileReader",
    "FileScope",
    "path_text",
    "relative_path",
]


class FileReader:
    """Expose the same chunk iteration for both backends."""

    def __init__(
        self,
        read: Callable[[int], Awaitable[bytes]],
        size: int | None,
        content_type: str | None = None,
    ) -> None:
        self.read_bytes = read
        self.size = size
        self.content_type = content_type

    async def read(self, size: int = -1) -> bytes:
        return await self.read_bytes(size)

    async def __aiter__(self) -> AsyncIterator[bytes]:
        while chunk := await self.read_bytes(READ_CHUNK_SIZE):
            yield chunk


def path_text(path: StrOrPath) -> str:
    value = path.as_posix() if isinstance(path, PurePath) else os.fspath(path)
    if isinstance(value, str):
        return value
    try:
        return value.decode("utf-8")
    except UnicodeDecodeError as error:
        raise FastSproutValueError("File paths must use UTF-8") from error


def relative_path(path: StrOrPath) -> str:
    path = path_text(path)
    parsed = PurePosixPath(path)
    if (
        parsed.is_absolute()
        or not parsed.parts
        or ".." in parsed.parts
        or any(character in path for character in ("\\", ":", "\0"))
    ):
        raise FastSproutValueError(
            f"Expected a relative file path, got {path!r}"
        )
    return parsed.as_posix()


class FileScope[StoreT: FileStoreable]:
    """Directory views share the lifetime of the original file context."""

    def __init__(self, backend: StoreT | None = None) -> None:
        self.backend: StoreT | None = backend

    def active(self) -> StoreT:
        if self.backend is None:
            raise FastSproutRuntimeError(
                "DataF requires an active file context"
            )
        return self.backend


class FileOperations[StoreT: FileStoreable]:
    """Route asynchronous binary file access to a configured backend."""

    def __init__(self, backend: StoreT, *, directory: StrOrPath = ".") -> None:
        self.file_scope: FileScope[StoreT] = FileScope(backend)
        directory = path_text(directory)
        self.base_path: PurePosixPath = PurePosixPath(
            relative_path(directory) if directory != "." else "."
        )

    @property
    def backend(self) -> StoreT:
        return self.file_scope.active()

    @property
    def directory(self) -> PurePosixPath:
        self.file_scope.active()
        return self.base_path

    def file_path(self, path: StrOrPath) -> str:
        key = self.directory / relative_path(path)
        if any(part.startswith(FILE_PREFIX) for part in key.parts):
            raise FastSproutValueError("Reserved DataF transaction path")
        return key.as_posix()

    @overload
    def open(
        self, path: StrOrPath, mode: Literal["rb"] = "rb"
    ) -> AbstractAsyncContextManager[FileReadable]: ...

    @overload
    def open(
        self, path: StrOrPath, mode: Literal["wb"]
    ) -> AbstractAsyncContextManager[FileWritable]: ...

    def open(
        self, path: StrOrPath, mode: Literal["rb", "wb"] = "rb"
    ) -> (
        AbstractAsyncContextManager[FileReadable]
        | AbstractAsyncContextManager[FileWritable]
    ):
        path = self.file_path(path)
        if mode == "rb":
            return self.backend.reader(path)
        if mode == "wb":
            return self.backend.writer(path)
        raise FastSproutValueError(f"Unsupported file mode {mode!r}")

    async def read_bytes(self, path: StrOrPath) -> bytes:
        async with self.open(path) as source:
            return await source.read()

    async def write_bytes(self, path: StrOrPath, data: bytes) -> int:
        async with self.open(path, "wb") as target:
            return await target.write(data)

    async def is_file(self, path: StrOrPath) -> bool:
        return await self.backend.is_file(self.file_path(path))

    async def remove(
        self, path: StrOrPath, *, missing_ok: bool = False
    ) -> None:
        path = self.file_path(path)
        if await self.backend.is_file(path):
            await self.backend.remove(path)
        elif not missing_ok:
            raise DataFileNotFoundError(path)

    async def copy(
        self,
        source: StrOrPath,
        destination: StrOrPath,
        *,
        to: FileTargetable | None = None,
    ) -> None:
        """Copy to this view or to another open file context."""
        target = self if to is None else to
        origin = self.file_path(source)
        path = target.file_path(destination)
        if isinstance(self.backend, FileTransaction) and not isinstance(
            target.backend, FileTransaction
        ):
            raise FastSproutRuntimeError(
                "Open both file views in the same context"
            )
        if self.backend is target.backend and await self.backend.same_file(
            origin, path
        ):
            raise FastSproutValueError("Source and destination must differ")
        await transfer(self.backend, origin, target.backend, path)

    async def move(
        self,
        source: StrOrPath,
        destination: StrOrPath,
        *,
        to: FileTargetable | None = None,
    ) -> None:
        source = path_text(source)
        await self.copy(source, destination, to=to)
        await self.remove(source)
