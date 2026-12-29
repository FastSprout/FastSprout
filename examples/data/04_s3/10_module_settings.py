"""Open an S3 client for each action using the module's settings."""

import asyncio

from common import FilesSettings

from fastsprout.actions import Service, action
from fastsprout.core import BaseSchema
from fastsprout.data.files import DataF
from fastsprout.data.files.s3 import S3Settings
from fastsprout.modular import Facade, Module


class StatusSchema(BaseSchema):
    message: str


class DocumentsService(Service):
    files: DataF = DataF.s3(S3Settings)

    @action
    async def check(self) -> StatusSchema:
        async with self.files.tempdir() as folder:
            path = f"{folder}/status.txt"
            await self.files.write_bytes(path, b"Ready")
            return StatusSchema(
                message=(await self.files.read_bytes(path)).decode()
            )


class Documents(Facade):
    documents: DocumentsService


async def main() -> None:
    settings = FilesSettings()
    if not settings.bucket:
        print("Set FILES_BUCKET to run the service against S3.")
        return
    async with Module(Documents, settings) as module:
        status = await module.documents.check()
        print(status.message)


if __name__ == "__main__":
    asyncio.run(main())
