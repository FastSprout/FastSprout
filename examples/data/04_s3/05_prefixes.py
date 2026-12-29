"""List direct children of an S3 prefix and walk the keys below it."""

import asyncio

from common import bucket


async def main() -> None:
    async with bucket() as files:
        await files.write_bytes("orders/paid/one.csv", b"Pen,2")
        await files.write_bytes("orders/open/two.csv", b"Paper,1")
        orders = await files.cd("orders")

        print(await orders.listdir())
        async for prefix, _, names in orders.walk():
            for name in names:
                print(prefix, name)


if __name__ == "__main__":
    asyncio.run(main())
