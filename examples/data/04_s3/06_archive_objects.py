"""Move CSV objects to an archive and keep the other keys in place."""

import asyncio

from common import bucket


async def main() -> None:
    async with bucket() as files:
        await files.write_bytes("inbox/sales.csv", b"Pen,2")
        await files.write_bytes("inbox/readme.txt", b"Monthly sales")
        await files.mkdir("archive")

        await (
            files.listdirp("inbox")
            .filter(lambda path: path.suffix == ".csv")
            .move("archive")
        )

        print("Inbox", await files.listdir("inbox"))
        print("Archive", await files.listdir("archive"))


if __name__ == "__main__":
    asyncio.run(main())
