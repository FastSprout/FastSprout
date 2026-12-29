"""Upload a local file in chunks without loading it all into memory."""

import asyncio

from common import bucket

from fastsprout.data.files import DataF


async def main() -> None:
    async with (
        DataF.local(".") as local,
        local.tempdir() as folder,
        bucket() as remote,
    ):
        path = f"{folder}/orders.csv"
        await local.write_bytes(path, b"item,count\nPen,3\n")

        await local.copy(path, "orders.csv", to=remote)

        print(await remote.listdir())


if __name__ == "__main__":
    asyncio.run(main())
