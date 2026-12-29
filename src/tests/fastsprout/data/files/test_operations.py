"""Run one file contract against local storage and an isolated S3 bucket."""

from collections.abc import AsyncIterator
from os import getenv
from pathlib import Path
from uuid import uuid4

import pytest
from aiobotocore.session import get_session

from fastsprout.core.exceptions import (
    FastSproutValueError,
)
from fastsprout.data.files import DataF, DataFileNotFoundError


class StoragePath[T: (str, bytes)]:
    def __init__(self, value: T) -> None:
        self.value: T = value
        self.calls = 0

    def __fspath__(self) -> T:
        self.calls += 1
        return self.value


@pytest.fixture(
    params=["local", pytest.param("s3", marks=pytest.mark.integration)]
)
async def files(
    request: pytest.FixtureRequest, tmp_path: Path
) -> AsyncIterator[DataF]:
    if request.param == "local":
        async with DataF.local(StoragePath(str(tmp_path / "files"))) as local:
            yield local
        return

    endpoint = getenv("FASTSPROUT_TEST_S3_ENDPOINT")
    if not endpoint:
        pytest.skip("S3 contract tests require an isolated endpoint")
    bucket = f"fastsprout-test-{uuid4().hex}"
    async with get_session().create_client(
        "s3", region_name="us-east-1", endpoint_url=endpoint
    ) as client:
        await client.create_bucket(Bucket=bucket)
        try:
            async with DataF.s3(
                bucket, region="us-east-1", endpoint=endpoint
            ) as remote:
                yield remote
        finally:
            result = await client.list_objects_v2(Bucket=bucket)
            for item in result.get("Contents", []):
                if "Key" in item:
                    await client.delete_object(Bucket=bucket, Key=item["Key"])
            await client.delete_bucket(Bucket=bucket)


class TestFileOperations:
    async def test_move_out_of_tempdir(self, files: DataF) -> None:
        # given
        await files.mkdir("reports/archive")
        await files.mkdir("reports/archive")
        async with files.tempdir() as directory:
            original = f"{directory}/draft"
            await files.write_bytes(original, b"report")
            # when
            await files.copy(original, f"{directory}/copy")
            await files.move(original, "reports/archive/saved")
            # then
            assert not await files.exists(original)
            assert await files.read_bytes(f"{directory}/copy") == b"report"
        assert not await files.exists(directory)
        assert await files.is_dir("reports")
        assert await files.exists("reports/archive")
        assert await files.read_bytes("reports/archive/saved") == b"report"

    async def test_invalid_operations_keep_original(self, files: DataF) -> None:
        # given
        await files.write_bytes("file", b"original")
        # when
        with pytest.raises(FastSproutValueError):
            await files.move("file", "./file")
        with pytest.raises(FastSproutValueError):
            await files.mkdir("file")
        with pytest.raises(FastSproutValueError):
            await files.copy("file", "../outside")
        with pytest.raises(DataFileNotFoundError):
            await files.remove("missing")
        await files.remove("missing", missing_ok=True)
        # then
        assert await files.read_bytes("file") == b"original"

    async def test_read_own_changes(self, files: DataF) -> None:
        await files.write_bytes("first", b"old")
        await files.write_bytes("second", b"move")
        await files.write_bytes("first", b"new")
        await files.move("second", "third")
        with pytest.raises(DataFileNotFoundError):
            await files.read_bytes("second")
        assert await files.read_bytes("first") == b"new"
        assert await files.read_bytes("third") == b"move"
        assert not await files.exists("second")

    async def test_path_like_inputs(self, files: DataF) -> None:
        # given
        await files.mkdir(StoragePath("reports"))
        reports = await files.cd(StoragePath("reports"))
        source = StoragePath("draft.csv")
        # when
        await reports.write_bytes(StoragePath("draft.csv"), b"report")
        await reports.move(source, StoragePath("final.csv"))
        await reports.listdirp(StoragePath(".")).copy(StoragePath("archive"))
        # then
        assert source.calls == 1
        assert await reports.exists(StoragePath("."))
        assert await reports.listdir(StoragePath("archive")) == ["final.csv"]
        saved = StoragePath("archive/final.csv")
        assert await reports.read_bytes(saved) == b"report"
        assert await reports.walk(StoragePath("archive")) == [
            ("archive", [], ["final.csv"])
        ]
        with pytest.raises(FastSproutValueError):
            await reports.read_bytes(StoragePath("../other"))

    async def test_byte_paths(self, files: DataF) -> None:
        # given
        await files.mkdir(b"inbox")
        inbox = await files.cd(StoragePath(b"inbox"))
        filename = StoragePath(b"caf\xc3\xa9.csv")
        await inbox.write_bytes(filename, b"report")
        # when
        await files.listdirp(b"inbox").copy(StoragePath(b"backup"))
        await files.listdir(StoragePath(b"inbox")).move(b"sent")
        # then
        assert await files.listdir(b"backup") == ["caf\xe9.csv"]
        assert await files.read_bytes("sent/caf\xe9.csv") == b"report"
        assert await inbox.listdirp(b".") == []
        with pytest.raises(FastSproutValueError, match="relative"):
            await inbox.read_bytes(b"../other")
        with pytest.raises(FastSproutValueError, match="UTF-8"):
            await inbox.read_bytes(b"\xff")

    async def test_stream_file_actions(self, files: DataF) -> None:
        # given
        await files.mkdir("reports/inbox/nested")
        reports = await files.cd("reports")
        await reports.write_bytes("inbox/a.csv", b"first")
        await reports.write_bytes("inbox/b.csv", b"second")
        await reports.write_bytes("inbox/note.txt", b"note")
        await reports.write_bytes("inbox/nested/c.csv", b"nested")

        async def csv(path: Path) -> bool:
            return path.suffix == ".csv"

        # when
        await reports.listdirp("inbox").filter(csv).copy(Path("archive"))
        await (
            reports.listdir("inbox")
            .filter(lambda name: name.endswith(".txt"))
            .take(1)
            .move("notes")
        )
        assert await reports.listdir("inbox") == ["a.csv", "b.csv", "nested"]
        await reports.listdirp("inbox").remove()
        # then
        assert await reports.listdir("archive") == ["a.csv", "b.csv"]
        assert await reports.read_bytes("archive/a.csv") == b"first"
        assert await reports.read_bytes("archive/b.csv") == b"second"
        assert await reports.read_bytes("notes/note.txt") == b"note"
        assert await reports.listdir("inbox") == ["nested"]
        assert await reports.read_bytes("inbox/nested/c.csv") == b"nested"

    async def test_stream_move_to_same_directory(self, files: DataF) -> None:
        # given
        await files.write_bytes("original", b"keep")
        # when
        with pytest.raises(FastSproutValueError, match="must differ"):
            await files.listdirp().move(".")
        # then
        assert await files.read_bytes("original") == b"keep"

    async def test_listing_paths(self, files: DataF) -> None:
        # given
        await files.mkdir("reports/archive")
        await files.write_bytes("reports/current.csv", b"new")
        reports = await files.cd(Path("reports"))
        # when
        paths = await files.listdirp("reports")
        csv = [
            path async for path in reports.listdirp() if path.suffix == ".csv"
        ]
        # then
        assert paths == [Path("reports/archive"), Path("reports/current.csv")]
        assert await files.is_dir(paths[0])
        assert await files.read_bytes(paths[1]) == b"new"
        assert csv == [Path("current.csv")]
        assert await reports.read_bytes(csv[0]) == b"new"
        assert await reports.listdirp(Path("archive")) == []
        with pytest.raises(FastSproutValueError):
            await reports.listdirp(Path("../other"))

    async def test_directory_views(self, files: DataF) -> None:
        # given
        assert await files.listdir() == []
        await files.mkdir("reports/archive")
        await files.write_bytes("reports/current.csv", b"before")
        reports = await files.cd("reports")
        # when
        await reports.copy("current.csv", "archive/old.csv")
        await reports.write_bytes("current.csv", b"new")
        async with reports.tempdir() as directory:
            assert await files.is_dir(f"reports/{directory}")
            await reports.write_bytes(f"{directory}/draft", b"ok")
        tree = [row async for row in reports.walk()]
        # then
        assert await files.cwd() == "."
        assert await files.exists(".")
        assert await reports.cwd() == "reports"
        assert await files.listdir() == ["reports"]
        assert await files.listdir("reports") == ["archive", "current.csv"]
        assert await reports.listdir("archive") == ["old.csv"]
        assert await reports.walk() == tree
        assert tree == [
            (".", ["archive"], ["current.csv"]),
            ("archive", [], ["old.csv"]),
        ]
        assert await files.read_bytes("reports/current.csv") == b"new"
        assert await reports.read_bytes("archive/old.csv") == b"before"
        assert [row async for row in files.walk("reports/archive")] == [
            ("reports/archive", [], ["old.csv"])
        ]

    async def test_invalid_directories(self, files: DataF) -> None:
        # given
        await files.mkdir("empty")
        # when
        empty = await files.cd("empty")
        # then
        assert await empty.listdir() == []
        with pytest.raises(DataFileNotFoundError):
            await files.cd("missing")
        with pytest.raises(DataFileNotFoundError):
            await files.listdir("missing")
        with pytest.raises(FastSproutValueError):
            await empty.listdir("../other")
