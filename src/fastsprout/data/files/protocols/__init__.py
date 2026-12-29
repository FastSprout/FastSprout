"""Public contracts for asynchronous binary files."""

import os
from collections.abc import AsyncIterator, Awaitable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Literal, Protocol, Self, overload, runtime_checkable

from fastsprout.core import AnyHttpUrl
from fastsprout.data.streams.protocols import AsyncValueStreamable
from fastsprout.data.types import PredicateCallable, StreamValue

__all__ = [
    "DataFable",
    "FileBackendable",
    "FileListingable",
    "FileReadable",
    "FileStoreable",
    "FileStreamable",
    "FileTargetable",
    "FileTransactionable",
    "FileWritable",
    "LocalSettingsReadable",
    "NativeCopyable",
    "S3Backendable",
    "S3DataFable",
    "S3SettingsReadable",
    "StrOrPath",
    "TransactionalBackendable",
    "WalkEntry",
]


type StrOrPath = str | bytes | os.PathLike[str] | os.PathLike[bytes]
type WalkEntry = tuple[str, list[str], list[str]]


class LocalSettingsReadable(Protocol):
    @property
    def root(self) -> StrOrPath: ...


class S3SettingsReadable(Protocol):
    @property
    def bucket(self) -> str: ...

    @property
    def region(self) -> str | None: ...

    @property
    def endpoint(self) -> AnyHttpUrl | str | None: ...


class FileStreamable[T: StreamValue](
    AsyncValueStreamable[T], Awaitable[list[T]], Protocol
):
    """Stream results or await the complete directory listing."""


class FileListingable[T: str | Path](FileStreamable[T], Protocol):
    """Select directory entries and process the selected files in order."""

    def filter(self, predicate: PredicateCallable[T]) -> Self: ...

    def take(self, n: int) -> Self: ...

    def drop(self, n: int) -> Self: ...

    async def copy(
        self, destination: StrOrPath, *, to: "FileTargetable | None" = None
    ) -> None: ...

    async def move(
        self, destination: StrOrPath, *, to: "FileTargetable | None" = None
    ) -> None: ...

    async def remove(self) -> None: ...


class FileReadable(Protocol):
    """Read or iterate over bytes while the file context is open."""

    @property
    def size(self) -> int | None: ...

    @property
    def content_type(self) -> str | None: ...

    async def read(self, size: int = -1) -> bytes: ...

    def __aiter__(self) -> AsyncIterator[bytes]: ...


class FileWritable(Protocol):
    """Write bytes while the file context is open."""

    async def write(self, data: bytes, /) -> int: ...


class FileStoreable(Protocol):
    """Open binary files identified by a relative path."""

    def reader(
        self, path: str
    ) -> AbstractAsyncContextManager[FileReadable]: ...

    def writer(
        self, path: str
    ) -> AbstractAsyncContextManager[FileWritable]: ...

    async def is_file(self, path: str) -> bool: ...

    async def same_file(self, source: str, destination: str) -> bool: ...

    async def remove(self, path: str) -> None: ...


class FileTargetable(Protocol):
    """Resolve destination paths relative to an open view."""

    @property
    def backend(self) -> FileStoreable: ...

    def file_path(self, path: StrOrPath) -> str: ...


@runtime_checkable
class NativeCopyable(Protocol):
    async def copy_from(
        self, storage: FileStoreable, source: str, target: str
    ) -> bool: ...


class FileBackendable(FileStoreable, Protocol):
    """Manage a local directory or a bucket."""

    async def is_dir(self, path: str) -> bool: ...

    async def mkdir(self, path: str) -> None: ...

    def entries(self, path: str) -> AsyncIterator[tuple[str, bool]]: ...

    def tempdir(
        self, parent: str = "."
    ) -> AbstractAsyncContextManager[str]: ...


class TransactionalBackendable(FileBackendable, Protocol):
    @property
    def identity(self) -> str: ...

    async def claim(self, path: str, token: bytes) -> None: ...

    async def revision(self, path: str) -> str | None: ...

    async def rmdir(self, path: str) -> None: ...


class S3Backendable(TransactionalBackendable, Protocol):
    """Sign access to an object key in the configured bucket."""

    async def presign(
        self, key: str, method: Literal["GET", "PUT"], expires_in: int
    ) -> str: ...


class FileTransactionable(Protocol):
    """Open asynchronous binary files independently of storage."""

    @overload
    def open(
        self, path: StrOrPath, mode: Literal["rb"] = "rb"
    ) -> AbstractAsyncContextManager[FileReadable]: ...

    @overload
    def open(
        self, path: StrOrPath, mode: Literal["wb"]
    ) -> AbstractAsyncContextManager[FileWritable]: ...

    async def read_bytes(self, path: StrOrPath) -> bytes: ...

    async def write_bytes(self, path: StrOrPath, data: bytes) -> int: ...

    async def copy(
        self,
        source: StrOrPath,
        destination: StrOrPath,
        *,
        to: "FileTargetable | None" = None,
    ) -> None: ...

    async def move(
        self,
        source: StrOrPath,
        destination: StrOrPath,
        *,
        to: "FileTargetable | None" = None,
    ) -> None: ...

    async def remove(
        self, path: StrOrPath, *, missing_ok: bool = False
    ) -> None: ...

    async def is_file(self, path: StrOrPath) -> bool: ...


class DataFable(FileTransactionable, FileTargetable, Protocol):
    """Manage files, directories and staged file changes."""

    async def cwd(self) -> str: ...

    async def cd(self, path: StrOrPath) -> Self: ...

    def listdir(self, path: StrOrPath = ".") -> FileListingable[str]: ...

    def listdirp(self, path: StrOrPath = ".") -> FileListingable[Path]: ...

    def walk(self, path: StrOrPath = ".") -> FileStreamable[WalkEntry]: ...

    async def exists(self, path: StrOrPath) -> bool: ...

    async def is_dir(self, path: StrOrPath) -> bool: ...

    async def mkdir(self, path: StrOrPath) -> None: ...

    def tempdir(self) -> AbstractAsyncContextManager[str]: ...

    async def recover(self) -> None: ...


class S3DataFable(DataFable, Protocol):
    """Share temporary read or write access to one object in this view."""

    async def presign(
        self,
        path: StrOrPath,
        *,
        method: Literal["GET", "PUT"] = "GET",
        expires_in: int = ...,
    ) -> str: ...
