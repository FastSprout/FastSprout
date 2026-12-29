"""Return an uploaded document as a downloadable attachment."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import Path
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestREST


@rest.post()
async def download(document: Path) -> Path:
    return document


async def main() -> None:
    api = REST()
    api.include(Module.from_namespace(__name__))
    async with TestREST(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/03-download/v0/download",
            files={"document": ("note.txt", b"Hello!")},
        )
        response.raise_for_status()
        print(response.headers["content-disposition"])
        print(response.text)


if __name__ == "__main__":
    asyncio.run(main())
