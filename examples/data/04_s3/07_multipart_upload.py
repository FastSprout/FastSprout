"""Write six MiB in one-MiB chunks to trigger a multipart upload on S3."""

import asyncio

from common import bucket


async def main() -> None:
    chunk = b"x" * (1024 * 1024)
    async with bucket() as files:
        async with files.open("export.bin", "wb") as target:
            for _ in range(6):
                await target.write(chunk)

        async with files.open("export.bin") as source:
            print(source.size, "bytes")


if __name__ == "__main__":
    asyncio.run(main())
