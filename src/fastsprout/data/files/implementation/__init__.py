"""Backend selection and directory operations for DataF."""

import os
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from copy import copy
from pathlib import Path, PurePosixPath
from typing import Literal, Self

from fastsprout.core import AnyHttpUrl, Depends, ValidationError
from fastsprout.core.depends.resource import ContextDependency
from fastsprout.core.exceptions import (
    FastSproutModuleNotFoundError,
    FastSproutValueError,
)
from fastsprout.data.streams.implementation import SimpleAsyncValueStream

from ..consts import DEFAULT_URL_TTL, MAX_URL_TTL
from ..exceptions import DataFileNotFoundError
from ..protocols import (
    FileBackendable,
    FileListingable,
    FileStreamable,
    LocalSettingsReadable,
    S3Backendable,
    S3SettingsReadable,
    StrOrPath,
    WalkEntry,
)
from .batch import file_batch, recover_batch
from .local import LocalFiles
from .operations import FileOperations, FileScope, path_text
from .streams import DirectoryWalk, FileNames

error: ModuleNotFoundError
try:
    # Local files must remain usable without the optional S3 SDK.
    # pylint: disable-next=local-import
    from ..s3 import open_s3_files
except ModuleNotFoundError as error:
    if error.name not in {"aiobotocore", "pydantic_settings"}:
        raise
    S3_PROVIDER = None
else:
    S3_PROVIDER = open_s3_files

__all__ = ["DataF", "FileContext", "S3DataF"]


def endpoint_url(url: AnyHttpUrl | str | None) -> str | None:
    if url is None:
        return None
    try:
        endpoint = AnyHttpUrl(url)
    except ValidationError as error:
        raise FastSproutValueError(
            "Expected an HTTP or HTTPS S3 endpoint"
        ) from error
    return (
        str(endpoint).removesuffix("/")
        if endpoint.path == "/"
        else str(endpoint)
    )


class DataF(FileOperations[FileBackendable]):
    """Use one binary file API for a local root or an S3 bucket."""

    @staticmethod
    def local(
        root: StrOrPath
        | type[LocalSettingsReadable]
        | Callable[..., StrOrPath],
    ) -> "FileContext[DataF]":
        """Open a directory directly or inject it for the duration of an action."""

        source = Depends(root if callable(root) else lambda: root)

        async def provide(
            config: StrOrPath | LocalSettingsReadable = source,
        ) -> AsyncIterator[DataF]:
            path = (
                config
                if isinstance(config, (str, bytes, os.PathLike))
                else config.root
            )
            backend = LocalFiles(path)
            await backend.mkdir(".")
            async with file_batch() as batch:
                files = DataF(batch.join(backend))
                try:
                    yield files
                finally:
                    files.file_scope.backend = None

        return FileContext(provide)

    @staticmethod
    def s3(
        bucket: str
        | S3SettingsReadable
        | Callable[..., str | S3SettingsReadable],
        *,
        region: str | None = None,
        endpoint: AnyHttpUrl | str | None = None,
    ) -> "FileContext[S3DataF]":
        """Resolve the current module's settings when opening a bucket."""

        source = Depends(bucket if callable(bucket) else lambda: bucket)

        async def provide(
            config: str | S3SettingsReadable = source,
        ) -> AsyncIterator[S3DataF]:
            if S3_PROVIDER is None:
                raise FastSproutModuleNotFoundError(
                    "Install fastsprout[s3] to use DataF.s3"
                )
            location, url = region, endpoint
            if isinstance(config, str):
                name = config
            else:
                name = config.bucket
                location = region or config.region
                url = config.endpoint if endpoint is None else endpoint
            async with file_batch() as batch:
                backend = await batch.clients.enter_async_context(
                    S3_PROVIDER(
                        name, region=location, endpoint=endpoint_url(url)
                    )
                )
                files = S3DataF(backend)
                files.file_scope.backend = batch.join(backend)
                try:
                    yield files
                finally:
                    files.file_scope.backend = None

        return FileContext(provide)

    async def cwd(self) -> str:
        """Return the working directory relative to the storage root."""
        return self.directory.as_posix()

    def directory_path(self, path: StrOrPath) -> str:
        path = path_text(path)
        return (
            self.directory.as_posix() if path == "." else self.file_path(path)
        )

    async def cd(self, path: StrOrPath) -> Self:
        """Return an independent view using the same backend and client."""
        directory = self.directory_path(path)
        if not await self.backend.is_dir(directory):
            raise DataFileNotFoundError(directory)
        view = copy(self)
        view.base_path = PurePosixPath(directory)
        return view

    def listdir(self, path: StrOrPath = ".") -> FileListingable[str]:
        """Stream direct children in backend order or await sorted names."""
        path = path_text(path)
        entries = self.backend.entries(self.directory_path(path))
        return FileNames(self, Path(path), SimpleAsyncValueStream(entries), str)

    def listdirp(self, path: StrOrPath = ".") -> FileListingable[Path]:
        """Yield child paths relative to this view, including the requested parent."""
        path = path_text(path)
        entries = self.backend.entries(self.directory_path(path))
        parent = Path(path)
        return FileNames(
            self, parent, SimpleAsyncValueStream(entries), parent.joinpath
        )

    def walk(self, path: StrOrPath = ".") -> FileStreamable[WalkEntry]:
        """Stream one directory at a time, top down, relative to this view."""
        path = path_text(path)
        return DirectoryWalk(
            self.backend, self.directory_path(path), Path(path).as_posix()
        )

    async def is_dir(self, path: StrOrPath) -> bool:
        return await self.backend.is_dir(self.directory_path(path))

    async def exists(self, path: StrOrPath) -> bool:
        path = path_text(path)
        return (path != "." and await self.is_file(path)) or await self.is_dir(
            path
        )

    async def mkdir(self, path: StrOrPath) -> None:
        """Create a directory and its parents. Existing directories are allowed."""
        path = self.file_path(path)
        if await self.backend.is_file(path):
            raise FastSproutValueError(f"A file already exists at {path!r}")
        await self.backend.mkdir(path)

    def tempdir(self) -> AbstractAsyncContextManager[str]:
        """Yield a relative path and remove its subtree on exit."""
        return self.backend.tempdir(self.directory.as_posix())

    async def recover(self) -> None:
        """Recover interrupted publication after stopping the previous writer."""
        self.file_scope.active()
        await recover_batch()


class S3DataF(DataF):
    """A bucket view with expiring links for direct object transfers."""

    def __init__(
        self, backend: S3Backendable, *, directory: StrOrPath = "."
    ) -> None:
        super().__init__(backend, directory=directory)
        self.bucket_backend = backend

    async def presign(
        self,
        path: StrOrPath,
        *,
        method: Literal["GET", "PUT"] = "GET",
        expires_in: int = DEFAULT_URL_TTL,
    ) -> str:
        """Sign one key for download or upload. The lifetime is in seconds."""
        if method not in ("GET", "PUT"):
            raise FastSproutValueError("Expected GET or PUT for a signed URL")
        if type(expires_in) is not int or not 1 <= expires_in <= MAX_URL_TTL:
            raise FastSproutValueError(
                f"Expected expires_in between 1 and {MAX_URL_TTL} seconds"
            )
        return await self.bucket_backend.presign(
            self.file_path(path), method, expires_in
        )


class FileContext[T: DataF](ContextDependency[T], DataF):
    """Declare a DataF field or open a typed file view with async with."""

    def __init__(self, provider: Callable[..., AsyncIterator[T]]) -> None:
        super().__init__(provider)
        self.file_scope: FileScope[FileBackendable] = FileScope()
