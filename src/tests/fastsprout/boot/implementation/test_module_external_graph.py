"""Show external imports without executing inspected packages."""

import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastsprout.boot.cli import boot
from fastsprout.boot.implementation.source_graph import source_graph


def test_external_imports_are_identified_without_importing_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    package = tmp_path / "fsgraph_app"
    external = tmp_path / "fsgraph_external"
    package.mkdir()
    external.mkdir()
    (package / "__init__.py").write_text(
        "import json\nimport fsgraph_external\nimport fsgraph_missing\n"
    )
    (external / "__init__.py").write_text("raise RuntimeError('executed')\n")
    monkeypatch.syspath_prepend(str(tmp_path))

    # when
    output = "\n".join(source_graph({"fsgraph_app"}))

    # then
    assert (
        '"external:fsgraph_external" [label="fsgraph_external (external)"'
        in output
    )
    assert (
        '"external:fsgraph_missing" [label="fsgraph_missing (not found)"'
        in output
    )
    assert (
        '"source:fsgraph_app" -> "external:fsgraph_external" [style=dashed, label="line 2"]'
        in output
    )
    assert (
        '"source:fsgraph_app" -> "external:fsgraph_missing" [style=dashed, label="line 3"]'
        in output
    )
    assert '"external:json"' not in output
    assert "fsgraph_external" not in sys.modules


def test_selected_single_file_is_not_treated_as_an_external_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    package = tmp_path / "fsgraph_package"
    package.mkdir()
    (package / "__init__.py").write_text("import fsgraph_single\n")
    (tmp_path / "fsgraph_single.py").write_text("value = 1\n")
    monkeypatch.syspath_prepend(str(tmp_path))

    # when
    output = "\n".join(source_graph({"fsgraph_package", "fsgraph_single"}))

    # then
    assert (
        '"source:fsgraph_single" [label="fsgraph_single (source analysis unavailable)"'
        in output
    )
    assert '"source:fsgraph_package" -> "source:fsgraph_single"' in output
    assert '"external:fsgraph_single"' not in output


def test_external_imports_are_reported_by_isolated_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    package = tmp_path / "fsgraph_cli"
    package.mkdir()
    (package / "__init__.py").write_text("import fsgraph_absent\n")
    (tmp_path / "app.py").write_text(
        "from fastsprout.boot import Boot\n"
        "from fastsprout.modular import Module\n"
        "class Adapter:\n"
        "    modules = (Module.from_namespace('fsgraph_cli'),)\n"
        "    async def __call__(self, host): raise RuntimeError('started')\n"
        "boot = Boot(Adapter())\n"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GRAPH_SECRET", "do-not-show")

    # when
    result = CliRunner().invoke(
        boot, ["boot", "graph", "--application", "app:boot"]
    )

    # then
    assert result.exit_code == 0, result.output
    assert (
        '"external:fsgraph_absent" [label="fsgraph_absent (not found)"'
        in result.output
    )
    assert "do-not-show" not in result.output
