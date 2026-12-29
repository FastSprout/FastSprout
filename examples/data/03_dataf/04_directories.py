"""Work in a subdirectory while keeping the original view at the root."""

import asyncio

from fastsprout.data.files import DataF


async def main() -> None:
    async with DataF.local("storage") as files:
        await files.mkdir("reports")
        reports = await files.cd("reports")
        await reports.write_bytes("sales.csv", b"total\n42\n")

        print(await files.cwd(), await reports.cwd())
        print(await files.is_dir("reports"))
        print(await files.is_file("reports/sales.csv"))


if __name__ == "__main__":
    asyncio.run(main())
