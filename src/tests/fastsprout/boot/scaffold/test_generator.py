"""Preserve destination and report errors before or during generation."""

from pathlib import Path

import pytest

from fastsprout.boot.scaffold import generate_module
from fastsprout.core import FastSproutError


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("non-python", "valid Python identifier"),
        ("tests", "conflicts with framework or test imports"),
        ("_hidden", "must be public"),
    ],
)
def test_invalid_package_name(tmp_path: Path, name: str, message: str) -> None:
    # given
    destination = tmp_path / "module"

    # when
    with pytest.raises(FastSproutError, match=message):
        generate_module(name, destination)

    # then
    assert not destination.exists()


def test_explicit_framework_source_requires_manifest(tmp_path: Path) -> None:
    # given
    destination = tmp_path / "module"

    # when
    with pytest.raises(FastSproutError, match=r"must contain pyproject\.toml"):
        generate_module("project", destination, fastsprout_source=tmp_path)

    # then
    assert not destination.exists()


def test_failed_lock_keeps_project_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    monkeypatch.setenv("UV_OFFLINE", "1")
    destination = tmp_path / "project"

    # when
    with pytest.raises(FastSproutError, match="project kept at"):
        generate_module(
            "project",
            destination,
            dependencies=("unavailable-fastsprout-test-distribution-7c0e773",),
            git=False,
        )

    # then
    assert (destination / "pyproject.toml").is_file()
    assert not (destination / "uv.lock").exists()
