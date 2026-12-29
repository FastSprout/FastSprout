"""Keep a finished file after its temporary directory is removed."""

import asyncio

from fastsprout.data.files import DataF


async def main() -> None:
    async with DataF.local("storage") as files, files.tempdir() as directory:
        draft = f"{directory}/draft.txt"
        await files.write_bytes(draft, b"Approved")
        await files.move(draft, "final.txt")
        print(await files.read_bytes("final.txt"))


if __name__ == "__main__":
    asyncio.run(main())
