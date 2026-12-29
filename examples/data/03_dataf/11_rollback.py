"""Keep the last published report when a required input is missing."""

import asyncio

from fastsprout.data.files import DataF, DataFileNotFoundError


async def main() -> None:
    async with DataF.local("storage/batch") as files:
        await files.write_bytes("report.txt", b"Published")

    try:
        async with DataF.local("storage/batch") as files:
            await files.write_bytes("report.txt", b"Draft")
            await files.copy("approval.txt", "receipt.txt")
    except DataFileNotFoundError:
        print("Missing approval")

    async with DataF.local("storage/batch") as files:
        print(await files.read_bytes("report.txt"))


if __name__ == "__main__":
    asyncio.run(main())
