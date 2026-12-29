"""Run DataF transfers against an isolated S3-compatible endpoint."""

from asyncio import CancelledError, Event, create_task, to_thread, wait_for
from os import getenv
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

import pytest
from aiobotocore.session import get_session

from fastsprout.data.files import DataF, DataFileNotFoundError
from fastsprout.data.files.consts import READ_CHUNK_SIZE, S3_PART_SIZE


async def test_sign_with_temporary_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "access")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "example-secret")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "example-token")
    # when
    async with DataF.s3(
        "bucket", region="us-east-1", endpoint="https://s3.example"
    ) as files:
        download = await files.presign(b"invoice.pdf")
        upload = await files.presign(
            "invoice.pdf", method="PUT", expires_in=604800
        )
    # then
    for url, ttl in ((download, "900"), (upload, "604800")):
        params = parse_qs(urlsplit(url).query)
        assert params["X-Amz-Expires"] == [ttl]
        assert params["X-Amz-Credential"][0].startswith("access/")
        assert params["X-Amz-Security-Token"] == ["example-token"]
        assert "example-secret" not in url


def transfer(request: Request) -> bytes:
    with urlopen(request, timeout=10) as response:
        return bytes(response.read())


@pytest.mark.integration
async def test_signed_transfers_multipart_and_abort() -> None:
    endpoint = getenv("FASTSPROUT_TEST_S3_ENDPOINT")
    if not endpoint:
        pytest.skip("Set FASTSPROUT_TEST_S3_ENDPOINT to an isolated endpoint")

    bucket = f"fastsprout-test-{uuid4().hex}"
    first = b"a" * S3_PART_SIZE
    last = b"end"
    wrote_part = Event()

    async with get_session().create_client(
        "s3", region_name="us-east-1", endpoint_url=endpoint
    ) as client:
        await client.create_bucket(Bucket=bucket)
        try:
            async with DataF.s3(
                bucket, region="us-east-1", endpoint=endpoint
            ) as files:

                async def interrupted() -> None:
                    async with files.open("file", "wb") as target:
                        await target.write(b"b" * S3_PART_SIZE)
                        wrote_part.set()
                        await Event().wait()

                async with files.tempdir() as prefix:
                    folder = await files.cd(prefix)
                    key = "a + b.txt"
                    put = await folder.presign(key, method="PUT", expires_in=60)
                    assert "X-Amz-Expires=60" in put
                    assert "X-Amz-Algorithm=AWS4-HMAC-SHA256" in put
                    await to_thread(
                        transfer,
                        Request(
                            put,
                            data=b"signed",
                            method="PUT",
                            headers={
                                "Content-Type": "application/octet-stream"
                            },
                        ),
                    )
                    assert (
                        await files.read_bytes(f"{prefix}/{key}") == b"signed"
                    )
                    get = await folder.presign(key)
                    assert await to_thread(transfer, Request(get)) == b"signed"

                async with files.open("file", "wb") as target:
                    await target.write(first)
                    await target.write(last)
                async with files.open("file") as source:
                    assert source.size == len(first) + len(last)
                    chunk = await source.read(READ_CHUNK_SIZE)
                    assert 0 < len(chunk) <= READ_CHUNK_SIZE
                    assert chunk == first[: len(chunk)]

                async with files.open("file") as source:
                    assert (
                        b"".join([chunk async for chunk in source])
                        == first + last
                    )

                task = create_task(interrupted())
                try:
                    await wait_for(wrote_part.wait(), timeout=10)
                finally:
                    task.cancel()
                    with pytest.raises(CancelledError):
                        await task

                uploads = await client.list_multipart_uploads(Bucket=bucket)
                assert not uploads.get("Uploads")
                async with files.open("file") as source:
                    assert await source.read() == first + last
                with pytest.raises(DataFileNotFoundError):
                    async with files.open("missing"):
                        pytest.fail("Opening a missing file must raise")
            info = await client.head_object(Bucket=bucket, Key="file")
            assert info["ContentLength"] == len(first) + len(last)
        finally:
            await client.delete_object(Bucket=bucket, Key="file")
            await client.delete_bucket(Bucket=bucket)
