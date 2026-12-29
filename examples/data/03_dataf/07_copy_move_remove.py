"""Copy a draft, publish the copy under a new name and remove the draft."""

import asyncio

from fastsprout.data.files import DataF


async def main() -> None:
    async with DataF.local("storage/drafts") as files:
        await files.write_bytes("draft.txt", b"Ready")
        await files.copy("draft.txt", "review.txt")
        await files.move("review.txt", "published.txt")
        await files.remove("draft.txt")
        print(await files.listdir())


if __name__ == "__main__":
    asyncio.run(main())
