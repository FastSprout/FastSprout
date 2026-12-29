"""Verify the S3 backend's DataF transfers without network access."""

import sys
from asyncio import CancelledError, Event, create_task, wait_for
from collections.abc import AsyncIterator
from importlib import reload
from typing import Literal, cast
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest

import fastsprout.data.files.implementation as implementation
from fastsprout.core.exceptions import (
    FastSproutModuleNotFoundError,
    FastSproutRuntimeError,
    FastSproutValueError,
)
from fastsprout.data.files import DataF, DataFileNotFoundError, S3DataF
from fastsprout.data.files.consts import S3_PART_SIZE
from fastsprout.data.files.s3 import S3Files, open_s3_files


@pytest.mark.parametrize("value", [b"", b"small"])
async def test_small_write(sdk: AsyncMock, value: bytes) -> None:
    async with DataF(S3Files(sdk, "bucket")).open("file", "wb") as target:
        assert await target.write(value) == len(value)
        sdk.put_object.assert_not_awaited()

    sdk.put_object.assert_awaited_once_with(
        Bucket="bucket", Key="file", Body=value
    )
    sdk.create_multipart_upload.assert_not_awaited()
    with pytest.raises(FastSproutRuntimeError, match="closed"):
        await target.write(b"extra")


async def test_write_sends_bounded_parts_before_exit(sdk: AsyncMock) -> None:
    async with DataF(S3Files(sdk, "bucket")).open("file", "wb") as target:
        await target.write(b"a" * (S3_PART_SIZE + 3))
        sdk.upload_part.assert_awaited_once()
        await target.write(b"tail")
        sdk.complete_multipart_upload.assert_not_awaited()

    assert [
        len(call.kwargs["Body"]) for call in sdk.upload_part.await_args_list
    ] == [S3_PART_SIZE, 7]
    sdk.complete_multipart_upload.assert_awaited_once_with(
        Bucket="bucket",
        Key="file",
        UploadId="upload",
        MultipartUpload={
            "Parts": [
                {"PartNumber": 1, "ETag": "etag"},
                {"PartNumber": 2, "ETag": "etag"},
            ]
        },
    )


async def test_cancellation_aborts_multipart_write(sdk: AsyncMock) -> None:
    started = Event()

    async def upload_part(**_kwargs: object) -> None:
        started.set()
        await Event().wait()

    async def write() -> None:
        async with DataF(S3Files(sdk, "bucket")).open("file", "wb") as target:
            await target.write(b"a" * S3_PART_SIZE)

    sdk.upload_part.side_effect = upload_part
    task = create_task(write())
    try:
        await wait_for(started.wait(), timeout=3)
    finally:
        task.cancel()
        with pytest.raises(CancelledError):
            await task
    sdk.abort_multipart_upload.assert_awaited_once_with(
        Bucket="bucket", Key="file", UploadId="upload"
    )
    sdk.complete_multipart_upload.assert_not_awaited()


async def test_partial_small_write_is_never_committed(sdk: AsyncMock) -> None:
    with pytest.raises(RuntimeError, match="interrupted"):
        async with DataF(S3Files(sdk, "bucket")).open("file", "wb") as target:
            await target.write(b"data")
            raise RuntimeError("interrupted")
    sdk.put_object.assert_not_awaited()
    sdk.abort_multipart_upload.assert_not_awaited()


async def test_read_metadata_and_early_close(sdk: AsyncMock) -> None:
    body = MagicMock()
    body.read = AsyncMock(return_value=b"hello")
    sdk.get_object.return_value = {
        "Body": body,
        "ContentLength": 10,
        "ContentType": "text/plain",
    }

    async with DataF(S3Files(sdk, "bucket")).open("file") as source:
        assert source.size == 10
        assert source.content_type == "text/plain"
        assert await source.read() == b"hello"
        body.read.assert_awaited_once_with(None)

    body.close.assert_called_once_with()


async def test_missing_s3_file_has_the_same_error_as_local(
    sdk: AsyncMock,
) -> None:
    sdk.get_object.side_effect = sdk.exceptions.NoSuchKey(
        {"Error": {"Code": "NoSuchKey"}}, "GetObject"
    )
    with pytest.raises(DataFileNotFoundError, match="missing"):
        async with DataF(S3Files(sdk, "bucket")).open("missing"):
            pytest.fail("Opening a missing file must raise")


async def test_client_context_owns_shutdown(sdk: AsyncMock) -> None:
    sdk.head_object.side_effect = sdk.exceptions.NoSuchKey(
        {"Error": {"Code": "NoSuchKey"}}, "HeadObject"
    )
    manager = MagicMock()
    manager.__aenter__.return_value = sdk
    with patch("fastsprout.data.files.s3.session.get_session") as session:
        session.return_value.create_client.return_value = manager
        async with DataF.s3(
            "bucket", region="us-east-1", endpoint="https://s3.example"
        ) as files:
            assert not await files.is_file("file")
            manager.__aexit__.assert_not_awaited()
        manager.__aexit__.assert_awaited_once_with(None, None, None)
        config = session.return_value.create_client.call_args.kwargs["config"]
        assert config.signature_version == "s3v4"
        session.return_value.create_client.assert_called_once_with(
            "s3",
            region_name="us-east-1",
            endpoint_url="https://s3.example",
            config=config,
        )


async def test_sdk_ignores_implicit_endpoint_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("AWS_ENDPOINT_URL", "https://unexpected.example")
    monkeypatch.setenv("AWS_ENDPOINT_URL_S3", "https://unexpected-s3.example")
    # when
    async with open_s3_files("reports", region="us-east-1") as default:
        async with open_s3_files(
            "reports", region="us-east-1", endpoint="https://explicit.example"
        ) as custom:
            # then
            assert "unexpected" not in default.identity
            assert custom.identity == "s3:https://explicit.example/reports"


@pytest.mark.parametrize("dependency", ["aiobotocore", "pydantic_settings"])
async def test_optional_sdk(dependency: str) -> None:
    # given
    with (
        patch.dict(vars(implementation)),
        patch.dict(sys.modules, {dependency: None}),
    ):
        del sys.modules["fastsprout.data.files.s3"]
        del sys.modules["fastsprout.data.files.s3.settings"]
        # when
        reload(implementation)
        # then
        with pytest.raises(FastSproutModuleNotFoundError, match="fastsprout"):
            async with implementation.DataF.s3("bucket"):
                pytest.fail("Missing SDK must prevent opening S3")
        with (
            patch.dict(sys.modules, {"fastsprout.data.files.s3": None}),
            pytest.raises(
                ModuleNotFoundError, match=r"fastsprout\.data\.files\.s3"
            ),
        ):
            reload(implementation)


async def test_s3_preserves_permission_errors(sdk: AsyncMock) -> None:
    # given
    sdk.head_object.side_effect = sdk.exceptions.ClientError(
        {"Error": {"Code": "403"}}, "HeadObject"
    )
    # when
    files = DataF(S3Files(sdk, "bucket"))
    # then
    with pytest.raises(sdk.exceptions.ClientError):
        await files.remove("denied", missing_ok=True)
    sdk.delete_object.assert_not_awaited()


async def test_s3_prefix_cleanup(sdk: AsyncMock) -> None:
    # given
    sdk.head_object.side_effect = sdk.exceptions.NoSuchKey(
        {"Error": {"Code": "404"}}, "HeadObject"
    )
    sdk.list_objects_v2.return_value = {"Contents": [{"Key": "logs/"}]}
    pages = MagicMock()
    sdk.get_paginator = MagicMock(return_value=pages)
    files = DataF(S3Files(sdk, "bucket"))
    # when
    await files.mkdir("logs")
    async with files.tempdir() as directory:
        pages.paginate.return_value.__aiter__.return_value = [
            {"Contents": [{"Key": f"{directory}/file"}]},
            {"Contents": [{"Key": f"{directory}/"}]},
        ]
    # then
    assert await files.exists("logs")
    with pytest.raises(FastSproutValueError, match="must differ"):
        await files.move("logs/file", "logs/./file")
    pages.paginate.assert_called_once_with(
        Bucket="bucket", Prefix=f"{directory}/"
    )
    assert [
        call.kwargs["Key"] for call in sdk.delete_object.await_args_list
    ] == [f"{directory}/file", f"{directory}/"]


async def test_s3_directory_pages(sdk: AsyncMock) -> None:
    # given
    pages = MagicMock()
    sdk.get_paginator = MagicMock(return_value=pages)
    pages.paginate.return_value.__aiter__.return_value = [
        {"Contents": [{"Key": "logs/"}, {"Key": "logs/z"}]},
        {"CommonPrefixes": [{"Prefix": "logs/archive/"}]},
    ]
    files = DataF(S3Files(sdk, "bucket"))
    # when
    names = await files.listdir("logs")
    # then
    assert names == ["archive", "z"]
    assert await files.is_dir(".")
    pages.paginate.assert_called_once_with(
        Bucket="bucket", Prefix="logs/", Delimiter="/"
    )
    pages.paginate.return_value.__aiter__.return_value = [{}]
    with pytest.raises(DataFileNotFoundError):
        await files.listdir("missing")


async def test_first_name_does_not_fetch_next_page(sdk: AsyncMock) -> None:
    # given
    async def pages() -> AsyncIterator[dict[str, list[dict[str, str]]]]:
        yield {"Contents": [{"Key": "logs/a.csv"}]}
        pytest.fail("A short read must not request the second page")

    paginator = MagicMock()
    paginator.paginate.return_value = pages()
    sdk.get_paginator = MagicMock(return_value=paginator)
    files = DataF(S3Files(sdk, "bucket"))
    # when
    names = files.listdir("logs")
    sdk.get_paginator.assert_not_called()
    first = await names.first()
    # then
    assert first == "a.csv"


async def test_link_methods(sdk: AsyncMock) -> None:
    # given
    files = S3DataF(S3Files(sdk, "bucket"), directory="reports")
    params = {"Bucket": "bucket", "Key": "reports/invoice.pdf"}
    # when
    await files.presign("invoice.pdf")
    await files.presign("invoice.pdf", method="PUT", expires_in=60)
    # then
    assert sdk.generate_presigned_url.await_args_list == [
        call("get_object", Params=params, ExpiresIn=900),
        call("put_object", Params=params, ExpiresIn=60),
    ]


async def test_reject_invalid_links_before_signing(sdk: AsyncMock) -> None:
    files = S3DataF(S3Files(sdk, "bucket"), directory="reports")
    for ttl in (0, 604801, True):
        with pytest.raises(FastSproutValueError, match="expires_in"):
            await files.presign("invoice.pdf", expires_in=ttl)
    with pytest.raises(FastSproutValueError, match="GET or PUT"):
        await files.presign(
            "invoice.pdf", method=cast(Literal["GET"], "DELETE")
        )
    with pytest.raises(FastSproutValueError, match="relative"):
        await files.presign("../private.pdf")
    sdk.generate_presigned_url.assert_not_awaited()
