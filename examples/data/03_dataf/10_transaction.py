"""Publish a report and keep its previous contents in the same commit."""

import asyncio

from fastsprout.data.files import DataF


async def main() -> None:
    async with DataF.local("storage") as files:
        await files.write_bytes("version.txt", b"v1")

    async with DataF.local("storage") as files:
        await files.copy("version.txt", "previous.txt")
        await files.write_bytes("version.txt", b"v2")
        print("Pending", await files.read_bytes("version.txt"))

    async with DataF.local("storage") as files:
        print("Published", await files.read_bytes("version.txt"))
        print("Previous", await files.read_bytes("previous.txt"))


if __name__ == "__main__":
    asyncio.run(main())
