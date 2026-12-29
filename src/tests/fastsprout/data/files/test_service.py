"""Resolve file declarations within the action that owns them."""

from asyncio import CancelledError, gather, sleep
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from fastsprout.actions import Service, action
from fastsprout.core import (
    AnyHttpUrl,
    BaseSchema,
    Depends,
    FastSproutError,
    ValidationError,
)
from fastsprout.core.exceptions import FastSproutValueError
from fastsprout.data.files import DataF
from fastsprout.data.files.s3 import S3Settings
from fastsprout.modular import BaseSettings, Facade, Module


class Settings(S3Settings):
    root: Path


class EnvironmentSettings(S3Settings, env_prefix="FILES_"):
    pass


class ArchiveSettings(S3Settings, env_prefix="ARCHIVE_"):
    pass


class NestedSettings(BaseSettings):
    storage: S3Settings


class FileSchema(BaseSchema):
    name: str


class DocumentsService(Service):
    files: DataF = DataF.local(Settings)
    archive: DataF = DataF.local(
        lambda settings=Depends(Settings): settings.root / "archive"
    )

    @action
    async def save(self, request: FileSchema) -> None:
        await self.files.write_bytes(request.name, b"source")
        await self.archive.write_bytes(request.name, b"copy")
        if request.name == "abort":
            raise FastSproutError("abort")


class ReportsService(Service):
    files: DataF = DataF.s3(S3Settings)

    @action
    async def check(self, request: FileSchema) -> None:
        files = self.files
        await sleep(0)
        assert self.files is files
        if request.name == "error":
            raise FastSproutError("failed")
        if request.name == "cancel":
            raise CancelledError


class NestedReportsService(ReportsService):
    files: DataF = DataF.s3(
        lambda config=Depends(NestedSettings): config.storage
    )


class Public(Facade):
    nested_reports: NestedReportsService
    documents: DocumentsService
    reports: ReportsService


class Archive(Facade):
    reports: ReportsService


async def test_each_module_uses_its_own_settings(tmp_path: Path) -> None:
    for name in ("first", "second"):
        # given
        settings = Settings(root=tmp_path / name, bucket=name)
        async with Module(Public, settings) as module:
            assert not settings.root.exists()
            # when
            await module.documents.save(FileSchema(name=name))
            # then
            assert (settings.root / name).read_bytes() == b"source"
            assert (settings.root / "archive" / name).read_bytes() == b"copy"


async def test_action_error_discards_both_file_fields(tmp_path: Path) -> None:
    async with Module(
        Public, Settings(root=tmp_path, bucket="reports")
    ) as module:
        with pytest.raises(FastSproutError, match="abort"):
            await module.documents.save(FileSchema(name="abort"))
        assert not (tmp_path / "abort").exists()
        assert not (tmp_path / "archive/abort").exists()


async def test_s3_clients_end_with_the_action(tmp_path: Path) -> None:
    # given
    settings = Settings(
        root=tmp_path,
        bucket="reports",
        endpoint=AnyHttpUrl("https://s3.example"),
    )
    managers = [MagicMock() for _ in range(4)]
    with patch(
        "fastsprout.data.files.implementation.S3_PROVIDER", side_effect=managers
    ) as open_bucket:
        async with Module(Public, settings) as module:
            open_bucket.assert_not_called()
            # when
            await gather(
                *(
                    module.reports.check(FileSchema(name=str(i)))
                    for i in range(2)
                )
            )
            with pytest.raises(FastSproutError, match="failed"):
                await module.reports.check(FileSchema(name="error"))
            with pytest.raises(CancelledError):
                await module.reports.check(FileSchema(name="cancel"))
            # then
            open_bucket.assert_called_with(
                "reports", region=settings.region, endpoint="https://s3.example"
            )
            for manager in managers:
                manager.__aenter__.assert_awaited_once()
                manager.__aexit__.assert_awaited_once()


async def test_file_views_expire_with_the_context(tmp_path: Path) -> None:
    # given
    declaration = DataF.local(tmp_path)
    with pytest.raises(FastSproutError, match="active file context"):
        await declaration.read_bytes("before")
    # when
    async with declaration as files:
        view = await files.cd(".")
        with pytest.raises(FastSproutError, match="already open"):
            async with declaration:
                pytest.fail("A context cannot replace its own open manager")
    # then
    with pytest.raises(FastSproutError, match="active file context"):
        await files.cwd()
    with pytest.raises(FastSproutError, match="active file context"):
        await view.write_bytes("after", b"invalid")
    with pytest.raises(FastSproutError, match="not open"):
        await declaration.__aexit__(None, None, None)


async def test_shared_service_uses_each_modules_s3_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.setenv("FILES_BUCKET", "exports")
    monkeypatch.setenv("FILES_ENDPOINT", "http://localhost:9000")
    monkeypatch.setenv("FILES_REGION", "us-east-1")
    monkeypatch.setenv("ARCHIVE_BUCKET", "history")
    monkeypatch.setenv("ARCHIVE_ENDPOINT", "https://archive.example")
    monkeypatch.setenv("ARCHIVE_REGION", "eu-central-1")
    request = FileSchema(name="report")
    with patch("fastsprout.data.files.implementation.S3_PROVIDER") as provider:
        async with (
            Module(Public, EnvironmentSettings) as exports,
            Module(Archive, ArchiveSettings) as archive,
        ):
            # when
            await gather(
                exports.reports.check(request), archive.reports.check(request)
            )
            await exports.reports.check(request)
            # then
            export_call = call(
                "exports", region="us-east-1", endpoint="http://localhost:9000"
            )
            archive_call = call(
                "history",
                region="eu-central-1",
                endpoint="https://archive.example",
            )
            provider.assert_has_calls(
                [export_call, archive_call, export_call], any_order=True
            )
            assert provider.call_count == 3


async def test_missing_module_bucket_never_uses_another_modules_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.setenv("FILES_BUCKET", "exports")
    monkeypatch.delenv("ARCHIVE_BUCKET", raising=False)
    async with Module(Public, EnvironmentSettings):
        # when
        with pytest.raises(FastSproutError, match="ArchiveSettings") as error:
            async with Module(Archive, ArchiveSettings):
                pytest.fail("Archive must supply its own bucket")
        # then
        assert "bucket" in str(error.value)


def test_s3_settings_require_a_bucket(monkeypatch: pytest.MonkeyPatch) -> None:
    # given
    monkeypatch.setenv("FILES_BUCKET", "unexpected")
    monkeypatch.setenv("BUCKET", "unexpected")
    # when
    with pytest.raises(ValidationError) as error:
        S3Settings.model_validate({})
    # then
    assert error.value.errors()[0]["loc"] == ("bucket",)


@pytest.mark.parametrize("endpoint", ["ftp://s3.example", "missing-host", ""])
async def test_bad_endpoint_fails_before_client_creation(endpoint: str) -> None:
    # given
    with patch("fastsprout.data.files.implementation.S3_PROVIDER") as provider:
        # when
        with pytest.raises(ValidationError):
            S3Settings.model_validate({"bucket": "docs", "endpoint": endpoint})
        with pytest.raises(FastSproutValueError, match="HTTP"):
            async with DataF.s3("docs", endpoint=endpoint):
                pytest.fail("An invalid endpoint must not open the bucket")
        # then
        provider.assert_not_called()


async def test_nested_s3_settings() -> None:
    # given
    settings = NestedSettings(
        storage=S3Settings(
            bucket="archive",
            region="us-east-1",
            endpoint=AnyHttpUrl("https://s3.example/prefix"),
        )
    )
    with patch("fastsprout.data.files.implementation.S3_PROVIDER") as provider:
        # when
        async with Module(Public, settings) as module:
            await module.nested_reports.check(FileSchema(name="ok"))
            # then
            provider.assert_called_once_with(
                "archive",
                region="us-east-1",
                endpoint="https://s3.example/prefix",
            )


async def test_s3_settings_ignore_ambient_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    for prefix in ("", "FILES_"):
        monkeypatch.setenv(prefix + "ENDPOINT", "https://unexpected.example")
        monkeypatch.setenv(prefix + "REGION", "unexpected")
    settings = S3Settings(bucket="reports")
    with patch("fastsprout.data.files.implementation.S3_PROVIDER") as provider:
        # when
        async with DataF.s3(settings):
            # then
            provider.assert_called_once_with(
                "reports", region=None, endpoint=None
            )
