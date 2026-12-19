"""Stream raw bytes with a typed response."""

import asyncio
from typing import AsyncIterator

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, StreamingResponseSchema, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


async def chunks() -> AsyncIterator[bytes]:
    yield b"first\n"
    yield b"second\n"


@rest.get()
async def download() -> StreamingResponseSchema:
    return StreamingResponseSchema(chunks(), media_type="text/plain")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        async with client.stream(
            "GET", "/api/03-raw-stream/v0/download"
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                print(line)


if __name__ == "__main__":
    asyncio.run(main())
