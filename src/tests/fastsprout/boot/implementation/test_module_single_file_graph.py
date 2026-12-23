"""Analyze standalone Python modules without importing their code."""

import sys
from pathlib import Path

import pytest

import fastsprout.boot.implementation.single_module_graph as single_module_graph
from fastsprout.boot.implementation.source_graph import source_graph
from fastsprout.core import FastSproutError


def test_single_file_imports_and_a_cross_package_cycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    package = tmp_path / "fsgraph_package"
    package.mkdir()
    (package / "__init__.py").write_text("import fsgraph_file\n")
    (package / "service.py").write_text("import fsgraph_file\n")
    (tmp_path / "fsgraph_file.py").write_text(
        "import json\n"
        "from fsgraph_package import service\n"
        "import fsgraph_missing_single\n"
        "raise RuntimeError('executed')\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    # when
    output = "\n".join(source_graph({"fsgraph_file", "fsgraph_package"}))

    # then
    assert '"source:fsgraph_file" [label="fsgraph_file"]' in output
    assert (
        '"source:fsgraph_file" -> "source:fsgraph_package.service" [style=dashed, label="line 2"]'
        in output
    )
    assert (
        '"source:fsgraph_file" -> "external:fsgraph_missing_single" [style=dashed, label="line 3"]'
        in output
    )
    assert "Source import cycle:" in output
    assert "fsgraph_file" not in sys.modules
    assert "fsgraph_package.service" not in sys.modules
    assert '"external:json"' not in output


def test_single_file_honors_python_source_encoding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    (tmp_path / "fsgraph_encoded.py").write_bytes(
        b"# coding: latin-1\nlabel = 'caf\xe9'\nimport fsgraph_absent\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    # when
    output = "\n".join(source_graph({"fsgraph_encoded"}))

    # then
    assert (
        '"source:fsgraph_encoded" -> "external:fsgraph_absent" [style=dashed, label="line 3"]'
        in output
    )
    assert "caf" not in output


def test_single_file_cycle_with_from_imports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    (tmp_path / "fsgraph_left_file.py").write_text(
        "from fsgraph_right_file import value\n"
        "from fsgraph_right_file import *\n"
    )
    (tmp_path / "fsgraph_right_file.py").write_text(
        "import fsgraph_left_file\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    # when
    output = "\n".join(
        source_graph({"fsgraph_left_file", "fsgraph_right_file"})
    )

    # then
    assert (
        '"source:fsgraph_left_file" -> "source:fsgraph_right_file" [style=dashed, label="line 1, 2"]'
        in output
    )
    assert "Source import cycle:" in output
    assert "fsgraph_left_file" not in sys.modules
    assert "fsgraph_right_file" not in sys.modules


def test_single_file_syntax_error_reports_filename_and_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    source = tmp_path / "fsgraph_invalid_file.py"
    source.write_text("value = 1\nif :\n")
    monkeypatch.syspath_prepend(str(tmp_path))

    # when
    with pytest.raises(
        FastSproutError, match=r"fsgraph_invalid_file\.py:2"
    ) as error:
        source_graph({"fsgraph_invalid_file"})

    # then
    assert str(source) in str(error.value)


def test_single_file_becomes_unreadable_during_analysis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    source = tmp_path / "fsgraph_unreadable_file.py"
    source.touch()
    monkeypatch.syspath_prepend(str(tmp_path))

    def deny_read(path: Path) -> None:
        assert path == source
        raise OSError("permission denied")

    monkeypatch.setattr(single_module_graph.tokenize, "open", deny_read)

    # when
    with pytest.raises(FastSproutError, match="permission denied") as error:
        source_graph({"fsgraph_unreadable_file"})

    # then
    assert str(source) in str(error.value)
