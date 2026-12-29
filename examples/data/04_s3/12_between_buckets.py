"""Copy an invoice and move a batch to a second bucket.

Set `FILES_ARCHIVE_BUCKET` to a different bucket on the same endpoint.
The example uses a temporary prefix in each bucket and cleans up both on exit.
"""

import asyncio

from common import FilesSettings

from fastsprout.data.files import DataF


async def main() -> None:
    settings = FilesSettings()
    if not settings.bucket or not settings.archive_bucket:
        print("Set FILES_BUCKET and FILES_ARCHIVE_BUCKET to two test buckets.")
        return

    async with (
        DataF.s3(settings) as source,
        DataF.s3(
            settings.archive_bucket,
            region=settings.region,
            endpoint=settings.endpoint,
        ) as archive,
        source.tempdir() as inbox,
        archive.tempdir() as folder,
    ):
        incoming = await source.cd(inbox)
        backup = await archive.cd(folder)
        await incoming.write_bytes("invoice.pdf", b"Invoice")
        await incoming.write_bytes("sales.csv", b"Pen,2")
        await incoming.copy("invoice.pdf", "invoice.pdf", to=backup)
        await (
            incoming.listdirp()
            .filter(lambda path: path.suffix == ".csv")
            .move("reports", to=backup)
        )
        print("Inbox", await incoming.listdir())
        print("Archive", await backup.listdir())
        print("Reports", await backup.listdir("reports"))


if __name__ == "__main__":
    asyncio.run(main())
