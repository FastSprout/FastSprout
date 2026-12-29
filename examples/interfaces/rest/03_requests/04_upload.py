"""Read an uploaded file in chunks with DataF."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Path
from fastsprout.data.files import DataF
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestREST


class UploadedDocumentSchema(BaseSchema):
    name: str
    bytes: int


@rest.post("/documents")
async def upload(file: Path) -> UploadedDocumentSchema:
    size = 0
    async with (
        DataF.local(file.parent) as files,
        files.open(file.name) as reader,
    ):
        async for chunk in reader:
            size += len(chunk)
    return UploadedDocumentSchema(name=file.name, bytes=size)


async def main() -> None:
    api = REST()
    api.include(Module.from_namespace(__name__))
    async with TestREST(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/04-upload/v0/documents",
            files={"file": ("note.txt", b"Hello!")},
        )
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
