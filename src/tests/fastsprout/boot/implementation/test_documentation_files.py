"""Reject unsafe generated documentation before replacing files."""

from pathlib import Path

import pytest

from fastsprout.boot.implementation.documentation_files import (
    write_documentation,
)
from fastsprout.core import FastSproutError


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        ["api", {}],
        [42, {}, "settings"],
        ["api", {}, 42],
        ["api", [], "settings"],
        ["api", {1: ""}, "settings"],
        ["api", {"module/file.md": 1}, "settings"],
        ["api", {"../outside": ""}, "settings"],
        ["api", {"/outside/file.md": ""}, "settings"],
        ["api", {"module": ""}, "settings"],
        ["api", {"module/invalid\\name": ""}, "settings"],
        ["api", {"module/file.md": "?"}, "settings"],
    ],
)
def test_invalid_output_is_rejected(tmp_path: Path, value: object) -> None:
    existing = tmp_path / "docs/generated/api.md"
    existing.parent.mkdir(parents=True)
    existing.write_text("Keep this\n")

    with pytest.raises(FastSproutError):
        write_documentation(tmp_path, value)

    assert existing.read_text() == "Keep this\n"


@pytest.mark.parametrize("value", ["{", "{}", "[1]", '["../outside"]'])
def test_invalid_manifest_is_rejected(tmp_path: Path, value: str) -> None:
    root = tmp_path / "docs/generated/modules"
    root.mkdir(parents=True)
    (root / ".fastsprout-manifest.json").write_text(value)

    with pytest.raises(FastSproutError):
        write_documentation(tmp_path, ["api", {}, "settings"])

    assert not (root.parent / "api.md").exists()


def test_module_documentation_cannot_follow_a_symlink_outside_generated_files(
    tmp_path: Path,
) -> None:
    root = tmp_path / "docs/generated/modules"
    root.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "module").symlink_to(outside, target_is_directory=True)

    with pytest.raises(FastSproutError, match="Invalid documentation path"):
        write_documentation(
            tmp_path, ["api", {"module/guide.md": ""}, "settings"]
        )

    assert not (outside / "guide.md").exists()
