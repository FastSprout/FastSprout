"""Write a report in parts and count its bytes without loading the whole file."""

import asyncio

from fastsprout.data.files import DataF


async def main() -> None:
    async with DataF.local("storage") as files:
        async with files.open("prices.csv", "wb") as target:
            await target.write(b"item,price\n")
            await target.write(b"Pen,12\n")

        async with files.open("prices.csv") as source:
            total = 0
            async for chunk in source:
                total += len(chunk)
            print(total, "bytes")


if __name__ == "__main__":
    asyncio.run(main())
