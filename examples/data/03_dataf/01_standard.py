"""Write a file and read it back with DataF."""

import asyncio

from fastsprout.data.files import DataF


async def main() -> None:
    async with DataF.local("storage") as files:
        await files.write_bytes("hello.txt", b"Hello, FastSprout!")
        content = await files.read_bytes("hello.txt")
        print(content.decode())


if __name__ == "__main__":
    asyncio.run(main())
