"""Preserve destination and report errors before or during generation."""

import ast
import tomllib
from pathlib import Path

import pytest

from fastsprout.boot.scaffold import Layer, generate_module
from fastsprout.core import FastSproutError


@pytest.mark.parametrize(
    "layers",
    [(), (Layer.ACTIONS,), (Layer.DATA,), (Layer.DATA_SQL, Layer.EVENTS)],
)
def test_generated_code_uses_public_imports(
    tmp_path: Path, layers: tuple[Layer, ...]
) -> None:
    # given
    destination = tmp_path / "project"

    # when
    generate_module(
        "example", destination, layers=layers, docs=True, lock=False, git=False
    )

    # then
    project = tomllib.loads((destination / "pyproject.toml").read_text())[
        "project"
    ]
    assert "scripts" not in project
    assert "standalone" not in project["optional-dependencies"]
    for path in (destination / "src").rglob("*.py"):
        tree = ast.parse(path.read_text())
        imports = {
            node.module.partition(".")[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and node.module
            and not node.level
        }
        imports.update(
            alias.name.partition(".")[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        )
        allowed = {"asyncio", "example", "fastsprout", "typing"}
        if path.is_relative_to(destination / "src/tests"):
            allowed.add("pytest")
        assert imports <= allowed, path
    assert (
        "from decimal import"
        not in (destination / "docs/development.md").read_text()
    )
    if Layer.DATA in layers or Layer.DATA_SQL in layers:
        entity = destination / "src/example/data/entities.py"
        assert "class PriceRecordEntity(" in entity.read_text()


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
