"""Keep the previous object when an input disappears during a multipart write."""

import asyncio

from common import bucket

from fastsprout.data.files import DataFileNotFoundError


async def main() -> None:
    async with bucket() as files:
        await files.write_bytes("bundle.bin", b"previous")
        try:
            async with files.open("bundle.bin", "wb") as target:
                await target.write(b"x" * (5 * 1024 * 1024))
                await target.write(await files.read_bytes("missing.bin"))
        except DataFileNotFoundError:
            print("Upload cancelled")

        print(await files.read_bytes("bundle.bin"))


if __name__ == "__main__":
    asyncio.run(main())
