"""Back up CSV files, move them to an archive and remove temporary files."""

import asyncio

from fastsprout.data.files import DataF


async def main() -> None:
    async with DataF.local(".") as root, root.tempdir() as directory:
        files = await root.cd(directory)
        await files.write_bytes("new/sales.csv", b"Pen,12")
        await files.write_bytes("new/tax.csv", b"Pen,2")
        await files.write_bytes("new/sales.tmp", b"draft")

        await (
            files.listdirp("new")
            .filter(lambda p: p.suffix == ".csv")
            .copy("backup")
        )
        await (
            files.listdir("new")
            .filter(lambda name: name.endswith(".csv"))
            .move("archive")
        )
        await (
            files.listdirp("new").filter(lambda p: p.suffix == ".tmp").remove()
        )

        print(await files.listdir("backup"))
        print(await files.listdir("archive"))
        print(await files.listdir("new"))


if __name__ == "__main__":
    asyncio.run(main())
