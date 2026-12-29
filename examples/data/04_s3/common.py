"""Use a fresh prefix for each run and remove it when the example exits."""

from typing import AsyncIterator

from fastsprout.core import asynccontextmanager
from fastsprout.data.files import DataF
from fastsprout.data.files.s3 import S3Settings

__all__ = ["FilesSettings", "bucket"]


class FilesSettings(S3Settings, env_prefix="FILES_"):
    """Use local files when the examples run without a test bucket."""

    bucket: str = ""
    archive_bucket: str = ""


@asynccontextmanager
async def bucket() -> AsyncIterator[DataF]:
    settings = FilesSettings()
    storage = DataF.s3(settings) if settings.bucket else DataF.local(".")
    async with storage as files, files.tempdir() as prefix:
        yield await files.cd(prefix)
