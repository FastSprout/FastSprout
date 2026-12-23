"""Preserve existing documentation when generated paths conflict."""

from pathlib import Path

import pytest

from fastsprout.boot.implementation.documentation_files import (
    write_documentation,
)
from fastsprout.core import FastSproutError


def test_parent_file_conflict_keeps_previous_documentation(
    tmp_path: Path,
) -> None:
    # given
    write_documentation(
        tmp_path, ["old api", {"old/index.md": ""}, "old settings"]
    )
    root = tmp_path / "docs/generated/modules"
    (root / "new").write_text("User file")

    # when
    with pytest.raises(FastSproutError, match="overwrite"):
        write_documentation(
            tmp_path, ["new api", {"new/index.md": ""}, "settings"]
        )

    # then
    assert (root / "new").read_text() == "User file"
    assert (root / "old/index.md").is_file()
    assert (root.parent / "api.md").read_text() == "old api"


def test_removed_generated_file_can_become_directory(tmp_path: Path) -> None:
    # given
    write_documentation(tmp_path, ["old", {"module/guide": ""}, "old"])

    # when
    write_documentation(tmp_path, ["new", {"module/guide/index.md": ""}, "new"])

    # then
    assert (tmp_path / "docs/generated/modules/module/guide/index.md").is_file()


def test_incoming_file_and_directory_conflict_keeps_previous_docs(
    tmp_path: Path,
) -> None:
    # given
    write_documentation(tmp_path, ["old", {"module/old.md": ""}, "old"])
    documents = {"module/guide": "", "module/guide/index.md": ""}

    # when
    with pytest.raises(FastSproutError, match="overwrite"):
        write_documentation(tmp_path, ["new", documents, "new"])

    # then
    assert (tmp_path / "docs/generated/modules/module/old.md").is_file()


def test_generated_file_replaced_by_user_directory_is_preserved(
    tmp_path: Path,
) -> None:
    # given
    write_documentation(tmp_path, ["old", {"module/guide": ""}, "old"])
    guide = tmp_path / "docs/generated/modules/module/guide"
    guide.unlink()
    guide.mkdir()
    (guide / "notes.md").write_text("User notes")

    # when
    with pytest.raises(FastSproutError, match="overwrite"):
        write_documentation(tmp_path, ["new", {"module/guide": ""}, "new"])

    # then
    assert (guide / "notes.md").read_text() == "User notes"
    assert (tmp_path / "docs/generated/api.md").read_text() == "old"


def test_stale_path_with_user_file_parent_is_rejected_before_removal(
    tmp_path: Path,
) -> None:
    # given
    write_documentation(
        tmp_path, ["old", {"first/index.md": "", "second/index.md": ""}, "old"]
    )
    root = tmp_path / "docs/generated/modules"
    (root / "second/index.md").unlink()
    (root / "second").rmdir()
    (root / "second").write_text("User file")

    # when
    with pytest.raises(FastSproutError, match="overwrite"):
        write_documentation(tmp_path, ["new", {}, "new"])

    # then
    assert (root / "first/index.md").is_file()
    assert (root / "second").read_text() == "User file"
    assert (root.parent / "api.md").read_text() == "old"


def test_stale_generated_file_replaced_by_directory_is_preserved(
    tmp_path: Path,
) -> None:
    # given
    write_documentation(tmp_path, ["old", {"module/guide": ""}, "old"])
    guide = tmp_path / "docs/generated/modules/module/guide"
    guide.unlink()
    guide.mkdir()
    (guide / "notes.md").write_text("User notes")

    # when
    with pytest.raises(FastSproutError, match="overwrite"):
        write_documentation(tmp_path, ["new", {}, "new"])

    # then
    assert (guide / "notes.md").read_text() == "User notes"
    assert (tmp_path / "docs/generated/api.md").read_text() == "old"


@pytest.mark.parametrize(
    "name", ["api.md", "configuration.md", "modules/.fastsprout-manifest.json"]
)
def test_generated_reference_symlink_cannot_replace_authored_file(
    tmp_path: Path, name: str
) -> None:
    # given
    write_documentation(tmp_path, ["old", {"module/guide.md": ""}, "old"])
    generated = tmp_path / "docs/generated"
    authored = tmp_path / "docs/authored.md"
    authored.write_text("User notes")
    (generated / name).unlink()
    (generated / name).symlink_to(authored)

    # when
    with pytest.raises(FastSproutError, match="overwrite"):
        write_documentation(tmp_path, ["new", {}, "new"])

    # then
    assert authored.read_text() == "User notes"
    assert (generated / "modules/module/guide.md").is_file()


@pytest.mark.parametrize("name", ["api.md", "configuration.md"])
def test_generated_reference_directory_is_preserved(
    tmp_path: Path, name: str
) -> None:
    # given
    write_documentation(tmp_path, ["old", {"module/guide.md": ""}, "old"])
    generated = tmp_path / "docs/generated"
    target = generated / name
    target.unlink()
    target.mkdir()
    (target / "notes.md").write_text("User notes")

    # when
    with pytest.raises(FastSproutError, match="overwrite"):
        write_documentation(tmp_path, ["new", {}, "new"])

    # then
    assert (target / "notes.md").read_text() == "User notes"
    assert (generated / "modules/module/guide.md").is_file()


def test_module_guide_symlink_cannot_replace_authored_file(
    tmp_path: Path,
) -> None:
    # given
    write_documentation(tmp_path, ["old", {"module/guide.md": ""}, "old"])
    root = tmp_path / "docs/generated/modules"
    authored = root / "module/notes.md"
    authored.write_text("User notes")
    guide = root / "module/guide.md"
    guide.unlink()
    guide.symlink_to(authored)

    # when
    with pytest.raises(FastSproutError, match="overwrite"):
        write_documentation(tmp_path, ["new", {"module/guide.md": ""}, "new"])

    # then
    assert authored.read_text() == "User notes"
    assert (root.parent / "api.md").read_text() == "old"


def test_module_parent_symlink_is_not_used_for_generated_files(
    tmp_path: Path,
) -> None:
    # given
    write_documentation(tmp_path, ["old", {"module/old.md": ""}, "old"])
    root = tmp_path / "docs/generated/modules"
    authored = root / "authored"
    authored.mkdir()
    (root / "module/link").symlink_to(authored, target_is_directory=True)

    # when
    with pytest.raises(FastSproutError, match="overwrite"):
        write_documentation(
            tmp_path, ["new", {"module/link/new.md": ""}, "new"]
        )

    # then
    assert not (authored / "new.md").exists()
    assert (root / "module/old.md").is_file()


@pytest.mark.parametrize("name", ["", "modules"])
def test_generated_directory_symlink_is_not_used(
    tmp_path: Path, name: str
) -> None:
    # given
    write_documentation(tmp_path, ["old", {"module/old.md": ""}, "old"])
    generated = tmp_path / "docs/generated"
    target = generated / name
    saved = tmp_path / "saved"
    target.rename(saved)
    target.symlink_to(saved, target_is_directory=True)

    # when
    with pytest.raises(FastSproutError, match="overwrite"):
        write_documentation(tmp_path, ["new", {}, "new"])

    # then
    assert target.is_symlink()
    assert any(saved.iterdir())


def test_documentation_directory_symlink_is_not_used(tmp_path: Path) -> None:
    # given
    write_documentation(tmp_path, ["old", {"module/old.md": ""}, "old"])
    docs = tmp_path / "docs"
    saved = tmp_path / "saved"
    docs.rename(saved)
    docs.symlink_to(saved, target_is_directory=True)

    # when
    with pytest.raises(FastSproutError, match="overwrite"):
        write_documentation(tmp_path, ["new", {}, "new"])

    # then
    assert (saved / "generated/api.md").read_text() == "old"
    assert (saved / "generated/modules/module/old.md").is_file()


@pytest.mark.parametrize("name", ["", "generated", "generated/modules"])
def test_documentation_directory_cannot_replace_user_file(
    tmp_path: Path, name: str
) -> None:
    # given
    target = tmp_path / "docs" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("User file")

    # when
    with pytest.raises(FastSproutError, match="overwrite"):
        write_documentation(tmp_path, ["new", {"module/guide.md": ""}, "new"])

    # then
    assert target.read_text() == "User file"
