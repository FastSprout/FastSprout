"""List names with listdir and read matching paths with listdirp."""

import asyncio

from fastsprout.data.files import DataF


async def main() -> None:
    async with DataF.local("storage") as files:
        await files.write_bytes("inbox/order.csv", b"Pen,12")
        await files.write_bytes("inbox/note.txt", b"Paid")

        print(await files.listdir("inbox"))
        async for path in files.listdirp("inbox"):
            if path.suffix == ".csv":
                print(path.as_posix(), await files.read_bytes(path))


if __name__ == "__main__":
    asyncio.run(main())
