"""Walk a directory tree and print each directory with its children."""

import asyncio

from fastsprout.data.files import DataF


async def main() -> None:
    async with DataF.local("storage") as files:
        await files.write_bytes("orders/current.csv", b"Pen,12")
        await files.write_bytes("orders/archive/previous.csv", b"Paper,8")

        async for root, directories, names in files.walk("orders"):
            print(root, directories, names)


if __name__ == "__main__":
    asyncio.run(main())
