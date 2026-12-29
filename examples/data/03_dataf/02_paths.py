"""Pass text, UTF-8 bytes and path objects to the same function."""

import asyncio

from fastsprout.data.files import DataF, DataFable, StrOrPath


async def read_title(files: DataFable, path: StrOrPath) -> str:
    content = await files.read_bytes(path)
    return content.decode().splitlines()[0]


async def main() -> None:
    async with DataF.local("storage/notes") as files:
        await files.write_bytes("plan.txt", b"Release plan\nRun the tests.")
        print(await read_title(files, b"plan.txt"))
        async for path in files.listdirp():
            print(path.name, await read_title(files, path))


if __name__ == "__main__":
    asyncio.run(main())
