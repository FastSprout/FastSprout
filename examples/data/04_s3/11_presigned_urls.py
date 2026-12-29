"""Grant direct upload and download access to one object for five minutes."""

import asyncio

from common import FilesSettings

from fastsprout.data.files import DataF


async def main() -> None:
    settings = FilesSettings()
    if not settings.bucket:
        print("Set FILES_BUCKET and configure AWS credentials to sign URLs.")
        return

    async with DataF.s3(settings) as files:
        key = "reports/invoice.pdf"
        upload = await files.presign(key, method="PUT", expires_in=300)
        download = await files.presign(key, expires_in=300)
        print("Separate upload and download links:", upload != download)


if __name__ == "__main__":
    asyncio.run(main())
