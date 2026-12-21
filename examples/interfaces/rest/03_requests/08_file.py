"""Accept an upload under an explicit multipart field name."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import File, Rest, ValidedUploadFile, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class DocumentSchema(BaseSchema):
    name: str | None
    bytes: int


@rest.post("/documents")
async def upload(
    file: Annotated[ValidedUploadFile, File(alias="document")],
) -> DocumentSchema:
    return DocumentSchema(name=file.filename, bytes=len(await file.read()))


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/08-file/v0/documents",
            files={"document": ("note.txt", b"Hello!")},
        )
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
