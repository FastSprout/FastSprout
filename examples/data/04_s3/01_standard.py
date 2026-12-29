"""Write an object and read it back from the same bucket."""

import asyncio

from common import bucket


async def main() -> None:
    async with bucket() as files:
        await files.write_bytes("hello.txt", b"Hello from FastSprout.")
        print((await files.read_bytes("hello.txt")).decode())


if __name__ == "__main__":
    asyncio.run(main())
