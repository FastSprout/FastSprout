"""Show observed source imports separately from declared dependencies."""

import py_compile
import sys
from pathlib import Path
from types import ModuleType
from zipfile import ZipFile

import pytest
from typer.testing import CliRunner

import fastsprout.boot.implementation.source_graph as source_graph_module
from fastsprout.boot import Boot
from fastsprout.boot.cli import boot
from fastsprout.boot.implementation.module_graph import module_graph
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Module


def test_source_imports_show_modules_and_lines_without_importing_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    provider = tmp_path / "fsgraph_provider"
    consumer = tmp_path / "fsgraph_consumer"
    provider.mkdir()
    consumer.mkdir()
    (provider / "__init__.py").write_text(
        "public_value = 1\nfrom . import public_value\n"
    )
    (provider / "domain.py").write_text("value = 1\n")
    (consumer / "__init__.py").write_text("")
    (consumer / "service.py").write_text(
        "from fsgraph_provider import domain\n"
        "raise RuntimeError('source was executed')\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(
        Module.from_namespace("fsgraph_consumer"),
        Module.from_namespace("fsgraph_provider"),
    )

    # when
    first = module_graph(Boot(api))
    second = module_graph(Boot(api))

    # then
    assert first == second
    assert 'label="Observed imports"' in first
    assert '"source:fsgraph_consumer.service"' in first
    assert '"source:fsgraph_provider.domain"' in first
    assert (
        '"namespace:fsgraph_consumer" -> "source:fsgraph_consumer" '
        '[style=dotted, label="source"];'
    ) in first
    assert (
        '"source:fsgraph_consumer.service" -> '
        '"source:fsgraph_provider.domain" [style=dashed, label="line 1"];'
    ) in first
    assert "fsgraph_consumer.service" not in sys.modules
    assert "fsgraph_provider.domain" not in sys.modules
    assert '"source:fsgraph_provider" -> "source:fsgraph_provider"' not in first
    assert "Source import cycle:" not in first


def test_source_import_cycle_is_reported_without_importing_modules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    package = tmp_path / "fsgraph_cycle"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "first.py").write_text("from . import second\n")
    (package / "second.py").write_text("from . import first\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(Module.from_namespace("fsgraph_cycle"))

    # when
    output = module_graph(Boot(api))

    # then
    assert (
        "Source import cycle: fsgraph_cycle.first -> fsgraph_cycle.second "
        "-> fsgraph_cycle.first"
    ) in output
    assert (
        '"source:fsgraph_cycle.first" -> "source:fsgraph_cycle.second" '
        '[style=dashed, label="line 1"];'
    ) in output
    assert (
        '"source:fsgraph_cycle.second" -> "source:fsgraph_cycle.first" '
        '[style=dashed, label="line 1"];'
    ) in output
    assert "fsgraph_cycle.first" not in sys.modules
    assert "fsgraph_cycle.second" not in sys.modules


def test_source_import_cycle_between_selected_packages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    for package, imported in (
        ("fsgraph_left", "fsgraph_right"),
        ("fsgraph_right", "fsgraph_left"),
    ):
        directory = tmp_path / package
        directory.mkdir()
        (directory / "__init__.py").write_text(f"import {imported}\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(
        Module.from_namespace("fsgraph_left"),
        Module.from_namespace("fsgraph_right"),
    )

    # when
    output = module_graph(Boot(api))

    # then
    assert (
        "Source import cycle: fsgraph_left -> fsgraph_right -> fsgraph_left"
        in output
    )
    assert '"source:fsgraph_left" -> "source:fsgraph_right"' in output
    assert '"source:fsgraph_right" -> "source:fsgraph_left"' in output
    assert "fsgraph_left" not in sys.modules
    assert "fsgraph_right" not in sys.modules


def test_cycle_path_is_directional_and_stable_across_cli_processes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    package = tmp_path / "fsgraph_path"
    package.mkdir()
    (package / "__init__.py").touch()
    for source, target in (("a", "b"), ("b", "c"), ("c", "a")):
        (package / f"{source}.py").write_text(f"from . import {target}\n")
    (tmp_path / "app.py").write_text(
        "from fastsprout.boot import Boot\n"
        "from fastsprout.modular import Module\n"
        "class Adapter:\n"
        "    modules = (Module.from_namespace('fsgraph_path'),)\n"
        "    async def __call__(self, host): raise RuntimeError('started')\n"
        "boot = Boot(Adapter())\n"
    )
    monkeypatch.chdir(tmp_path)
    command = ["boot", "graph", "--application", "app:boot"]

    # when
    first = CliRunner().invoke(boot, command)
    second = CliRunner().invoke(boot, command)

    # then
    assert first.exit_code == second.exit_code == 0, first.output
    assert first.output == second.output
    assert (
        "Source import cycle: fsgraph_path.a -> fsgraph_path.b "
        "-> fsgraph_path.c -> fsgraph_path.a"
    ) in first.output


def test_single_file_namespace_identifies_unavailable_analysis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    (tmp_path / "fsgraph_single.py").write_text("value = 1\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(Module.from_namespace("fsgraph_single"))

    # when
    output = module_graph(Boot(api))

    # then
    assert '"namespace:fsgraph_single"' in output
    assert "fsgraph_single (source analysis unavailable)" in output
    assert "fsgraph_single" not in sys.modules


def test_dynamic_namespace_identifies_unavailable_analysis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.setitem(
        sys.modules, "fsgraph_dynamic", ModuleType("fsgraph_dynamic")
    )
    api = Rest()
    api.include(Module.from_namespace("fsgraph_dynamic"))

    # when
    output = module_graph(Boot(api))

    # then
    assert "fsgraph_dynamic (source analysis unavailable)" in output


def test_bytecode_only_package_identifies_unavailable_analysis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    package = tmp_path / "fsgraph_bytecode"
    package.mkdir()
    source = package / "__init__.py"
    source.write_text("value = 1\n")
    py_compile.compile(str(source), cfile=str(package / "__init__.pyc"))
    source.unlink()
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(Module.from_namespace("fsgraph_bytecode"))

    # when
    output = module_graph(Boot(api))

    # then
    assert "fsgraph_bytecode (source analysis unavailable)" in output


def test_zip_imported_package_identifies_unavailable_analysis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    archive = tmp_path / "packages.zip"
    with ZipFile(archive, "w") as package:
        package.writestr("fsgraph_zipped/__init__.py", "value = 1\n")
    monkeypatch.syspath_prepend(str(archive))
    api = Rest()
    api.include(Module.from_namespace("fsgraph_zipped"))

    # when
    output = module_graph(Boot(api))

    # then
    assert "fsgraph_zipped (source analysis unavailable)" in output


def test_invalid_package_source_raises_fastsprout_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    package = tmp_path / "fsgraph_invalid"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "broken.py").write_text("def broken(:\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(Module.from_namespace("fsgraph_invalid"))

    # when
    with pytest.raises(
        FastSproutError, match="Cannot analyze module imports"
    ) as error:
        module_graph(Boot(api))

    # then
    assert error.value.__cause__ is not None
    assert f"{package / 'broken.py'}:1" in str(error.value)


def test_unreadable_source_raises_fastsprout_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    package = tmp_path / "fsgraph_unreadable"
    package.mkdir()
    (package / "__init__.py").touch()
    monkeypatch.syspath_prepend(str(tmp_path))

    def deny_read(
        *_packages: str, include_external_packages: bool, cache_dir: None = None
    ) -> None:
        assert cache_dir is None
        assert include_external_packages
        raise OSError("permission denied")

    monkeypatch.setattr(source_graph_module, "build_graph", deny_read)
    api = Rest()
    api.include(Module.from_namespace("fsgraph_unreadable"))

    # when
    with pytest.raises(FastSproutError, match="permission denied") as error:
        module_graph(Boot(api))

    # then
    assert isinstance(error.value.__cause__, OSError)
