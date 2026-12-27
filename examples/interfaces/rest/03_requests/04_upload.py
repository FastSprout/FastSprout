"""Validate a multipart upload with FastSprout schemas."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import REST, ValidedUploadFile, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestREST


class UploadedDocumentSchema(BaseSchema):
    name: str
    bytes: int


@rest.post("/documents")
async def upload(file: ValidedUploadFile) -> UploadedDocumentSchema:
    content = await file.read()
    return UploadedDocumentSchema(name=file.filename, bytes=len(content))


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
