"""Native object copies and bounded transfers between different backends."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from os import getenv
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from aiobotocore.session import get_session

from fastsprout.core.exceptions import FastSproutRuntimeError
from fastsprout.data.files import (
    DataF,
    DataFileNotFoundError,
    FileWritable,
    LocalFiles,
)
from fastsprout.data.files.consts import S3_PART_SIZE
from fastsprout.data.files.implementation.transaction import transfer
from fastsprout.data.files.s3 import S3Files
from fastsprout.data.files.s3.copy import copy_object


async def test_server_side_copy(sdk: AsyncMock) -> None:
    source, target = S3Files(sdk, "a"), S3Files(sdk, "b")
    assert await source.revision("source") == "tag"
    await transfer(source, "source", target, "dest")
    sdk.copy_object.assert_awaited_once_with(
        Bucket="b",
        Key="dest",
        CopySource={"Bucket": "a", "Key": "source"},
        CopySourceIfMatch="tag",
    )
    sdk.get_object.assert_not_awaited()
    sdk.put_object.assert_not_awaited()


async def test_part_ranges_and_abort(sdk: AsyncMock) -> None:
    with patch("fastsprout.data.files.s3.copy.COPY_LIMIT", S3_PART_SIZE):
        await copy_object(
            sdk,
            "b",
            "dest",
            {"Bucket": "a", "Key": "source"},
            S3_PART_SIZE + 1,
            "tag",
        )
        assert [
            item.kwargs["CopySourceRange"]
            for item in sdk.upload_part_copy.await_args_list
        ] == ["bytes=0-5242879", "bytes=5242880-5242880"]
        sdk.complete_multipart_upload.assert_awaited_once()
        sdk.upload_part_copy.return_value = {"CopyPartResult": {}}
        with pytest.raises(FastSproutRuntimeError, match="ETag"):
            await copy_object(
                sdk,
                "b",
                "dest",
                {"Bucket": "a", "Key": "source"},
                S3_PART_SIZE + 1,
                "tag",
            )
        sdk.abort_multipart_upload.assert_awaited_once_with(
            Bucket="b", Key="dest", UploadId="upload"
        )


async def test_copy_errors(sdk: AsyncMock) -> None:
    a, b = S3Files(sdk, "a"), S3Files(sdk, "b")
    sdk.copy_object.side_effect = sdk.exceptions.ClientError(
        {"Error": {"Code": "AccessDenied"}}, "CopyObject"
    )
    assert not await b.copy_from(a, "source", "dest")
    with pytest.raises(sdk.exceptions.ClientError):
        await a.copy_from(a, "source", "dest")
    sdk.head_object.side_effect = sdk.exceptions.NoSuchKey(
        {"Error": {"Code": "NoSuchKey"}}, "HeadObject"
    )
    with pytest.raises(DataFileNotFoundError):
        await b.copy_from(a, "missing", "dest")
    sdk.put_object.side_effect = sdk.exceptions.ClientError(
        {"Error": {"Code": "PreconditionFailed"}}, "PutObject"
    )
    with pytest.raises(FastSproutRuntimeError, match="publishing"):
        await b.claim("lock", b"key")
    sdk.put_object.side_effect = sdk.exceptions.ClientError(
        {"Error": {"Code": "AccessDenied"}}, "PutObject"
    )
    with pytest.raises(sdk.exceptions.ClientError):
        await b.claim("lock", b"key")
    await b.rmdir("folder")
    sdk.delete_object.assert_awaited_once_with(Bucket="b", Key="folder/")


async def test_stream_between_backends(sdk: AsyncMock, tmp_path: Path) -> None:
    local = LocalFiles(tmp_path)
    bucket = S3Files(sdk, "a")
    (tmp_path / "receipt").write_bytes(b"paid")
    await transfer(local, "receipt", bucket, "paid")
    sdk.put_object.assert_awaited_once_with(
        Bucket="a", Key="paid", Body=b"paid"
    )
    body = MagicMock()
    body.read = AsyncMock(side_effect=[b"pa", b"id", b""])
    sdk.get_object.return_value = {"Body": body, "ContentLength": 4}
    await transfer(bucket, "paid", local, "download")
    assert (tmp_path / "download").read_bytes() == b"paid"
    body.read.side_effect = [b"pa", b""]
    with pytest.raises(FastSproutRuntimeError, match="source read"):
        await transfer(bucket, "paid", local, "download")
    assert (tmp_path / "download").read_bytes() == b"paid"

    @asynccontextmanager
    async def short_write(path: str) -> AsyncIterator[FileWritable]:
        writer = AsyncMock()
        writer.write.return_value = 0
        yield writer

    with (
        patch.object(bucket, "writer", short_write),
        pytest.raises(FastSproutRuntimeError, match="destination write"),
    ):
        await transfer(local, "receipt", bucket, "short")


@pytest.mark.integration
async def test_cross_bucket_commit_and_abort(tmp_path: Path) -> None:
    endpoint = getenv("FASTSPROUT_TEST_S3_ENDPOINT")
    if not endpoint:
        pytest.skip("Set FASTSPROUT_TEST_S3_ENDPOINT to an isolated endpoint")
    origin, archive = f"a-{uuid4().hex}", f"b-{uuid4().hex}"
    async with get_session().create_client(
        "s3", region_name="us-east-1", endpoint_url=endpoint
    ) as client:
        await client.create_bucket(Bucket=origin)
        await client.create_bucket(Bucket=archive)
        try:
            payload = b"p" * (S3_PART_SIZE + 1)
            await client.put_object(Bucket=origin, Key="report", Body=payload)
            with pytest.raises(FastSproutRuntimeError, match="rollback"):
                async with (
                    DataF.s3(
                        origin, region="us-east-1", endpoint=endpoint
                    ) as source,
                    DataF.s3(
                        archive, region="us-east-1", endpoint=endpoint
                    ) as target,
                ):
                    await source.move("report", "old", to=target)
                    raise FastSproutRuntimeError("rollback")
            assert not (await client.list_objects_v2(Bucket=archive)).get(
                "Contents"
            )
            with patch(
                "fastsprout.data.files.s3.copy.COPY_LIMIT", S3_PART_SIZE
            ):
                async with (
                    DataF.s3(
                        origin, region="us-east-1", endpoint=endpoint
                    ) as source,
                    DataF.s3(
                        archive, region="us-east-1", endpoint=endpoint
                    ) as target,
                    DataF.local(tmp_path) as local,
                ):
                    await source.listdirp().move("reports", to=target)
                    await target.copy("reports/report", "local", to=local)
                    assert not (
                        await client.list_objects_v2(
                            Bucket=archive, Prefix="reports/"
                        )
                    ).get("Contents")
            assert (tmp_path / "local").read_bytes() == payload
            assert not (await client.list_objects_v2(Bucket=origin)).get(
                "Contents"
            )
            async with DataF.s3(
                archive, region="us-east-1", endpoint=endpoint
            ) as files:
                assert await files.read_bytes("reports/report") == payload
        finally:
            for bucket in (origin, archive):
                for item in (await client.list_objects_v2(Bucket=bucket)).get(
                    "Contents", []
                ):
                    if "Key" in item:
                        await client.delete_object(
                            Bucket=bucket, Key=item["Key"]
                        )
                await client.delete_bucket(Bucket=bucket)
