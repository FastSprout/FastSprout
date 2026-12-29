"""Keep a published object and discard the temporary keys used to build it."""

import asyncio

from common import bucket


async def main() -> None:
    async with bucket() as files:
        async with files.tempdir() as prefix:
            draft = f"{prefix}/report.csv"
            await files.write_bytes(draft, b"total\n42\n")
            await files.copy(draft, "published.csv")

        print(await files.listdir())
        print("Draft exists", await files.exists(draft))


if __name__ == "__main__":
    asyncio.run(main())
