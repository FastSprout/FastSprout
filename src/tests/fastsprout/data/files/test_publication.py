"""Test the file boundary, including interruption during publication."""

import asyncio
import sys
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest

import fastsprout.data.files.implementation.journal as journal
from fastsprout.core.exceptions import (
    FastSproutRuntimeError,
    FastSproutValueError,
)
from fastsprout.data.files import DataF, LocalFiles
from fastsprout.data.files.consts import LOCK_KEY
from fastsprout.data.files.implementation.transaction import FileTransaction


async def test_commit_and_rollback(tmp_path: Path) -> None:
    report = tmp_path / "report"
    report.write_bytes(b"old")
    with pytest.raises(asyncio.CancelledError):
        async with DataF.local(tmp_path) as files:
            await files.write_bytes("report", b"new")
            assert await files.read_bytes("report") == b"new"
            assert report.read_bytes() == b"old"
            raise asyncio.CancelledError
    assert report.read_bytes() == b"old"
    async with DataF.local(tmp_path) as files:
        await files.write_bytes("report", b"new")
    assert report.read_bytes() == b"new"
    assert list(tmp_path.iterdir()) == [report]


async def test_move_across_views(tmp_path: Path) -> None:
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir()
    (left / "invoice").write_bytes(b"bill")
    async with DataF.local(left) as source, DataF.local(right) as target:
        await target.mkdir("2026")
        folder = await target.cd("2026")
        await source.copy("invoice", "first", to=folder)
        await source.listdirp().move("batch", to=folder)
        assert not await source.exists("invoice")
        assert await folder.read_bytes("batch/invoice") == b"bill"
        assert (left / "invoice").exists()
        assert not (right / "2026").exists()
    assert not list(left.iterdir())
    assert (right / "2026/first").read_bytes() == b"bill"
    assert (right / "2026/batch/invoice").read_bytes() == b"bill"


async def test_nested_error_aborts_outer_write(tmp_path: Path) -> None:
    with pytest.raises(FastSproutRuntimeError, match="nested"):
        async with DataF.local(tmp_path) as files:
            await files.write_bytes("result", b"pending")
            with pytest.raises(ValueError):
                async with DataF.local(tmp_path) as nested:
                    assert await nested.read_bytes("result") == b"pending"
                    raise ValueError("cancel")
    assert not list(tmp_path.iterdir())


async def test_conflicting_writers(tmp_path: Path) -> None:
    async def competing_write() -> None:
        async with DataF.local(tmp_path) as other:
            await other.write_bytes("state", b"second")

    with pytest.raises(FastSproutRuntimeError, match="Concurrent"):
        async with DataF.local(tmp_path) as files:
            await files.write_bytes("state", b"first")
            await asyncio.create_task(competing_write())
    assert (tmp_path / "state").read_bytes() == b"second"


async def test_commit_failure_restores_all_participants(tmp_path: Path) -> None:
    left, right = tmp_path / "a", tmp_path / "b"
    left.mkdir()
    right.mkdir()
    (left / "src").write_bytes(b"src")
    (right / "dest").write_bytes(b"previous")
    remove = LocalFiles.remove

    async def fail_removal(storage: LocalFiles, path: str) -> None:
        if path == "src":
            raise OSError("delete failed")
        await remove(storage, path)

    with (
        patch.object(LocalFiles, "remove", fail_removal),
        pytest.raises(OSError, match="delete failed"),
    ):
        async with (
            DataF.local(left) as source,
            DataF.local(right) as destination,
        ):
            await source.move("src", "dest", to=destination)
            await destination.write_bytes("new/other", b"new")
    assert (left / "src").read_bytes() == b"src"
    assert (right / "dest").read_bytes() == b"previous"
    assert not (right / "new").exists()


async def test_recover_after_process_exit(tmp_path: Path) -> None:
    # Exit after both replacements, before the coordinator removes its undo record.
    script = """
import asyncio
import os
import sys
from fastsprout.data.files import DataF
import fastsprout.data.files.implementation.journal as journal

apply = journal.apply
async def crash(*args):
    await apply(*args)
    os._exit(17)

async def main():
    journal.apply = crash
    async with DataF.local(sys.argv[1]) as a, DataF.local(sys.argv[2]) as b:
        await a.move('src', 'dest', to=b)

asyncio.run(main())
"""
    left, right = tmp_path / "a", tmp_path / "b"
    left.mkdir()
    (left / "src").write_bytes(b"old")
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-c", script, str(left), str(right)
    )
    assert await asyncio.wait_for(process.wait(), timeout=20) == 17
    async with DataF.local(left) as source:
        with pytest.raises(FastSproutRuntimeError, match="needs recovery"):
            await source.exists("src")
        with pytest.raises(FastSproutRuntimeError, match="every transaction"):
            await source.recover()
    async with DataF.local(right) as target:
        with pytest.raises(FastSproutRuntimeError, match="coordinator"):
            await target.recover()
    async with DataF.local(left) as source, DataF.local(right) as target:
        await source.recover()
        await source.recover()
        assert await source.read_bytes("src") == b"old"
        assert not await target.exists("dest")
        with pytest.raises(FastSproutRuntimeError, match="fresh"):
            await source.recover()
    assert list(left.iterdir()) == [left / "src"]
    assert not list(right.iterdir())


async def test_unfinished_rollback_keeps_backups(tmp_path: Path) -> None:
    (tmp_path / "original").write_bytes(b"old")
    with (
        patch.object(journal, "apply", side_effect=OSError("commit failed")),
        patch.object(journal, "restore", side_effect=OSError("offline")),
        pytest.raises(OSError, match="offline"),
    ):
        async with DataF.local(tmp_path) as files:
            await files.write_bytes("original", b"replacement")
    assert (tmp_path / LOCK_KEY).exists()
    async with DataF.local(tmp_path) as files:
        await files.recover()
    assert (tmp_path / "original").read_bytes() == b"old"


async def test_fences_and_invalid_paths(tmp_path: Path) -> None:
    async with DataF.local(tmp_path) as files:
        with pytest.raises(FastSproutValueError, match="Reserved"):
            await files.write_bytes(LOCK_KEY, b"")
        transaction = files.backend
    with pytest.raises(FastSproutRuntimeError, match="closed"):
        await transaction.is_file("x")
    a, b = LocalFiles(tmp_path / "a"), LocalFiles(tmp_path / "b")
    for store in (a, b):
        await store.mkdir(".")
        lock = journal.LockSchema(token=uuid4(), leader=store.identity)
        await store.claim(LOCK_KEY, lock.model_dump_json().encode())
    with pytest.raises(FastSproutRuntimeError, match="already publishing"):
        await a.claim(LOCK_KEY, b"invalid")
    async with DataF.local(a.root) as left, DataF.local(b.root):
        with pytest.raises(FastSproutRuntimeError, match="Different"):
            await left.recover()
    with pytest.raises(FastSproutRuntimeError, match="same context"):
        await FileTransaction(a, "one").copy_from(
            FileTransaction(b, "two"), "a", "b"
        )


@pytest.mark.parametrize(
    "key, backup", [(LOCK_KEY, None), ("dest", "untrusted")]
)
async def test_invalid_journal_paths(
    tmp_path: Path, key: str, backup: str | None
) -> None:
    record = journal.BackupSchema(files={key: backup}, directories=[])
    with pytest.raises(FastSproutValueError, match="Invalid journal"):
        await journal.restore(LocalFiles(tmp_path), record, "token")


async def test_conflicting_file_and_directory_names(tmp_path: Path) -> None:
    folder = tmp_path / "folder"
    folder.mkdir()
    with pytest.raises(FastSproutValueError, match="found a directory"):
        async with DataF.local(tmp_path) as files:
            assert not await files.is_file("folder")
            await files.write_bytes("folder", b"bad")
    with pytest.raises(FastSproutValueError, match="found a file"):
        async with DataF.local(tmp_path) as files:
            await files.write_bytes("file", b"content")
            await files.write_bytes("file/child", b"bad")
    assert list(tmp_path.iterdir()) == [folder]
    record = journal.BackupSchema(files={}, directories=[LOCK_KEY])
    with pytest.raises(FastSproutValueError, match="Invalid journal"):
        await journal.restore(LocalFiles(tmp_path), record, "token")


async def test_move_rejects_an_alias_and_an_unmanaged_store(
    tmp_path: Path,
) -> None:
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "report").write_bytes(b"old")
    async with DataF.local(tmp_path) as source, DataF.local(nested) as target:
        with pytest.raises(FastSproutValueError, match="must differ"):
            await source.move("nested/report", "report", to=target)
        with pytest.raises(FastSproutRuntimeError, match="same context"):
            await source.move(
                "nested/report", "out", to=DataF(LocalFiles(tmp_path))
            )
    assert (nested / "report").read_bytes() == b"old"
    assert not (tmp_path / "out").exists()


async def test_overlapping_writes_fail_before_publication(
    tmp_path: Path,
) -> None:
    nested = tmp_path / "nested"
    with pytest.raises(FastSproutValueError, match="Overlapping"):
        async with DataF.local(tmp_path) as root, DataF.local(nested) as folder:
            await root.write_bytes("nested/report", b"first")
            await folder.write_bytes("report", b"second")
    assert not list(nested.iterdir())


async def test_recover_after_commit_keeps_new_files(tmp_path: Path) -> None:
    with (
        patch.object(journal, "release", side_effect=OSError("interrupted")),
        pytest.raises(OSError, match="interrupted"),
    ):
        async with DataF.local(tmp_path) as files:
            await files.write_bytes("result", b"published")
    async with DataF.local(tmp_path) as files:
        await files.recover()
        assert await files.read_bytes("result") == b"published"
    assert not (tmp_path / LOCK_KEY).exists()
