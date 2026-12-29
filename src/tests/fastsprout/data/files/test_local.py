"""Local DataF uses the same binary contract as object storage."""

from collections.abc import Generator
from pathlib import Path
from typing import Literal, cast
from unittest.mock import patch

import pytest

from fastsprout.core.exceptions import FastSproutValueError
from fastsprout.data.files import DataF, DataFileNotFoundError, LocalFiles


async def test_local_read_write_and_rollback(tmp_path: Path) -> None:
    files = DataF(LocalFiles(tmp_path))

    async with files.open("reports/value.txt", "wb") as target:
        assert await target.write(b"hello") == 5
        assert await target.write(b" world") == 6

    with pytest.raises(RuntimeError, match="interrupted"):
        async with files.open("reports/value.txt", "wb") as target:
            await target.write(b"incomplete")
            raise RuntimeError("interrupted")

    async with files.open("reports/value.txt") as source:
        assert source.size == 11
        assert source.content_type is None
        assert await source.read(5) == b"hello"
        assert [chunk async for chunk in source] == [b" world"]

    assert list((tmp_path / "reports").iterdir()) == [
        tmp_path / "reports/value.txt"
    ]


async def test_missing_local_file(tmp_path: Path) -> None:
    with pytest.raises(DataFileNotFoundError, match="missing"):
        async with DataF(LocalFiles(tmp_path)).open("missing"):
            pytest.fail("Opening a missing file must raise")


@pytest.mark.parametrize(
    "path", ["/absolute", "a/../b", ".", "a\\b", "c:relative"]
)
def test_dataf_rejects_non_relative_keys(tmp_path: Path, path: str) -> None:
    with pytest.raises(FastSproutValueError, match="relative file path"):
        DataF(LocalFiles(tmp_path)).open(path)


def test_other_modes_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(FastSproutValueError, match="Unsupported file mode"):
        DataF(LocalFiles(tmp_path)).open("file", cast(Literal["rb"], "r"))


async def test_symlink_cannot_escape_local_root(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    (root / "link").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(FastSproutValueError, match="leaves the file root"):
        async with DataF(LocalFiles(root)).open("link/outside", "wb"):
            pytest.fail("Opening a file outside the root must raise")


async def test_move_cannot_delete_aliased_source(tmp_path: Path) -> None:
    # given
    source = tmp_path / "source"
    source.write_bytes(b"keep")
    (tmp_path / "link").symlink_to(source)
    # when
    async with DataF.local(bytes(tmp_path)) as files:
        with pytest.raises(FastSproutValueError, match="symlink"):
            await files.move("source", "link")
    # then
    assert source.read_bytes() == b"keep"


async def test_transaction_rejects_aliases(tmp_path: Path) -> None:
    # given
    source = tmp_path / "source"
    source.write_bytes(b"keep")
    (tmp_path / "alias").hardlink_to(source)
    # when
    async with DataF.local(tmp_path) as changes:
        with pytest.raises(FastSproutValueError, match="must differ"):
            await changes.move("source", "alias")
    # then
    assert source.read_bytes() == b"keep"


async def test_directory_stream_closes_on_short_read(tmp_path: Path) -> None:
    # given
    closed = False

    def scan() -> Generator[tuple[str, bool]]:
        nonlocal closed
        try:
            yield "first.csv", False
            pytest.fail("The stream read beyond the requested entry")
        finally:
            closed = True

    # when
    async with DataF.local(tmp_path) as files:
        with patch(
            "fastsprout.data.files.implementation.local.scan",
            return_value=scan(),
        ):
            names = await files.listdir().take(1).to_list()
    # then
    assert names == ["first.csv"]
    assert closed


async def test_stream_copy_reads_only_selected_entries(tmp_path: Path) -> None:
    # given
    def scan() -> Generator[tuple[str, bool]]:
        yield "skip.csv", False
        yield "first.csv", False
        pytest.fail("The transfer read beyond the requested entry")

    async with DataF.local(tmp_path) as files:
        await files.write_bytes("first.csv", b"first")
        # when
        with patch(
            "fastsprout.data.files.implementation.local.scan",
            return_value=scan(),
        ):
            await files.listdir().drop(1).take(1).copy("out")
        # then
        assert await files.read_bytes("out/first.csv") == b"first"
        assert await files.read_bytes("first.csv") == b"first"


async def test_stream_move_stops_on_failure(tmp_path: Path) -> None:
    # given
    def scan() -> Generator[tuple[str, bool]]:
        yield "first", False
        yield "missing", False
        pytest.fail("A failed transfer must stop the listing")

    async with DataF.local(tmp_path) as files:
        await files.write_bytes("first", b"saved")
        # when
        with (
            patch(
                "fastsprout.data.files.implementation.local.scan",
                return_value=scan(),
            ),
            pytest.raises(DataFileNotFoundError),
        ):
            await files.listdirp().move("sent")
        # then
        assert not await files.exists("first")
        assert await files.read_bytes("sent/first") == b"saved"
