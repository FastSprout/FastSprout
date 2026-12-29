"""Accept an upload under an explicit multipart field name."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Path
from fastsprout.interfaces.rest import REST, File, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestREST


class DocumentSchema(BaseSchema):
    name: str
    bytes: int


@rest.post("/documents")
async def upload(
    file: Annotated[Path, File(alias="document")],
) -> DocumentSchema:
    return DocumentSchema(name=file.name, bytes=file.stat().st_size)


async def main() -> None:
    api = REST()
    api.include(Module.from_namespace(__name__))
    async with TestREST(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/08-file/v0/documents",
            files={"document": ("note.txt", b"Hello!")},
        )
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
