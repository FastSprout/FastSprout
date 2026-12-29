"""Download an object into a local file and check its size."""

import asyncio

from common import bucket

from fastsprout.data.files import DataF


async def main() -> None:
    async with (
        bucket() as remote,
        DataF.local(".") as local,
        local.tempdir() as folder,
    ):
        await remote.write_bytes("receipt.txt", b"Paid in full")
        path = f"{folder}/receipt.txt"

        await remote.copy("receipt.txt", path, to=local)

        async with local.open(path) as receipt:
            print(receipt.size, "bytes")


if __name__ == "__main__":
    asyncio.run(main())
