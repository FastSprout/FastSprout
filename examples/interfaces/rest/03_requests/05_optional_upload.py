"""Accept an optional document as a multipart upload."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, ValidedUploadFile, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class DocumentUploadSchema(BaseSchema):
    title: str
    file: ValidedUploadFile


class UploadedDocumentSchema(BaseSchema):
    title: str
    bytes: int


@rest.post("/documents")
async def upload(
    request: DocumentUploadSchema | None = None,
) -> UploadedDocumentSchema | None:
    if request is None:
        return None
    return UploadedDocumentSchema(
        title=request.title, bytes=len(await request.file.read())
    )


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        url = "/api/05-optional-upload/v0/documents"
        empty = await client.post(url)
        uploaded = await client.post(
            url, data={"title": "Note"}, files={"file": ("note.txt", b"Hello!")}
        )
        empty.raise_for_status()
        uploaded.raise_for_status()
        print(empty.json())
        print(uploaded.json())


if __name__ == "__main__":
    asyncio.run(main())
