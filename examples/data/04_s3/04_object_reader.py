"""Inspect the object size and read only its first four bytes."""

import asyncio

from common import bucket


async def main() -> None:
    async with bucket() as files:
        await files.write_bytes("invoice.pdf", b"%PDF-1.7\n")
        async with files.open("invoice.pdf") as document:
            print(document.size, "bytes")
            print(await document.read(4))


if __name__ == "__main__":
    asyncio.run(main())
