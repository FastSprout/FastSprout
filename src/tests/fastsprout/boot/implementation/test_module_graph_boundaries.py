"""Show statically identifiable imports outside a module facade."""

from collections.abc import Iterator
from importlib.metadata import Distribution
from pathlib import Path

import pytest

from fastsprout.boot import Boot
from fastsprout.boot.implementation.facade_imports import (
    unexported_facade_import,
)
from fastsprout.boot.implementation.module_graph import module_graph
from fastsprout.boot.implementation.source_boundaries import source_boundaries
from fastsprout.interfaces.rest import Rest

from .conftest import load_installed_module


class ExplodingExports(list[str]):
    def __iter__(self) -> Iterator[str]:
        raise AssertionError("custom exports must not be iterated")


def test_unknown_facade_is_not_imported(tmp_path: Path) -> None:
    assert not unexported_facade_import(
        tmp_path / "missing.py", "absent_facade", {1}
    )


def test_graph_flags_unexported_facade_symbols(
    installed_modules: Path,
) -> None:
    # given
    provider = installed_modules / "example_a.py"
    provider.write_text(provider.read_text() + "\n__all__ = ['Public']\n")
    consumer = load_installed_module("example_b")
    source = installed_modules / "example_b.py"
    line = len(source.read_text().splitlines()) + 1
    source.write_text(
        source.read_text()
        + "from example_a import (\n    events as other_events,\n)\n"
    )
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert '"source:example_b" -> "source:example_a"' in output
    assert "possible facade violation" in output
    assert str(line) in output
    assert consumer.events == []


@pytest.mark.parametrize(
    "exports", [None, ["Public", 1], ExplodingExports(["Public"])]
)
def test_graph_does_not_guess_unknown_facade_exports(
    installed_modules: Path, exports: object
) -> None:
    # given
    provider = load_installed_module("example_a")
    vars(provider)["__all__"] = exports
    consumer = load_installed_module("example_b")
    source = installed_modules / "example_b.py"
    source.write_text(source.read_text() + "from example_a import events\n")
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert '"source:example_b" -> "source:example_a"' in output
    assert "possible facade violation" not in output


def test_graph_does_not_guess_without_recorded_source(
    installed_modules: Path,
) -> None:
    # given
    provider = load_installed_module("example_a")
    vars(provider)["__all__"] = ["Public"]
    consumer = load_installed_module("example_b")
    source = installed_modules / "example_b.py"
    source.write_text(source.read_text() + "from example_a import events\n")
    (installed_modules / "example_b.pyi").touch()
    record = installed_modules / "example_b-1.0.dist-info/RECORD"
    record.write_text("example_b.pyi,,\n")
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert '"source:example_b" -> "source:example_a"' in output
    assert "possible facade violation" not in output


def test_graph_allows_exported_and_wildcard_facade_imports(
    installed_modules: Path,
) -> None:
    # given
    provider = load_installed_module("example_a")
    vars(provider)["__all__"] = ["Public"]
    consumer = load_installed_module("example_b")
    source = installed_modules / "example_b.py"
    source.write_text(
        source.read_text()
        + "from example_a import Public as exported\n"
        + "from example_a import *\n"
    )
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert '"source:example_b" -> "source:example_a"' in output
    assert "possible facade violation" not in output


def test_graph_flags_import_from_another_modules_private_file(
    installed_modules: Path,
) -> None:
    # given
    consumer = load_installed_module("example_b")
    private = installed_modules / "example_a_private.py"
    private.write_text("raise RuntimeError('private source executed')\n")
    source = installed_modules / "example_b.py"
    text = source.read_text()
    source.write_text(text + "import example_a_private\n")
    for package, files in (
        ("a", ("example_a.py", "example_a_private.py")),
        ("b", ("example_b.py",)),
    ):
        record = installed_modules / f"example_{package}-1.0.dist-info/RECORD"
        record.write_text("".join(f"{name},,\n" for name in files))
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert '"source:example_b" -> "source:example_a_private"' in output
    assert "possible facade violation" in output
    assert output.count("possible facade violation") == 1
    assert f"line {len(text.splitlines()) + 1}" in output
    assert consumer.events == []


def test_ambiguous_source_ownership_is_not_reported_as_a_violation(
    installed_modules: Path,
) -> None:
    # given
    consumer = load_installed_module("example_b")
    private = installed_modules / "example_a_shared.py"
    private.write_text("value = 1\n")
    source = installed_modules / "example_b.py"
    source.write_text(source.read_text() + "import example_a_shared\n")
    for package in ("a", "b"):
        record = installed_modules / f"example_{package}-1.0.dist-info/RECORD"
        record.write_text(f"example_{package}.py,,\nexample_a_shared.py,,\n")
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert '"source:example_b" -> "source:example_a_shared"' in output
    assert "possible facade violation" not in output
    assert '"distribution:example-b" -> "distribution:example-a";' in output


def test_imports_inside_the_same_distribution_are_allowed(
    installed_modules: Path,
) -> None:
    # given
    consumer = load_installed_module("example_b")
    (installed_modules / "example_b_internal.py").write_text("value = 1\n")
    source = installed_modules / "example_b.py"
    source.write_text(source.read_text() + "import example_b_internal\n")
    for package, files in (
        ("a", ("example_a.py",)),
        ("b", ("example_b.py", "example_b_internal.py")),
    ):
        record = installed_modules / f"example_{package}-1.0.dist-info/RECORD"
        record.write_text("".join(f"{name},,\n" for name in files))
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert '"source:example_b" -> "source:example_b_internal"' in output
    assert "possible facade violation" not in output


def test_recorded_package_identifies_its_imported_submodule(
    installed_modules: Path,
) -> None:
    # given
    consumer = load_installed_module("example_b")
    provider = installed_modules / "example_a_aux"
    provider.mkdir()
    (provider / "__init__.py").write_text("")
    (provider / "facade.py").write_text("class Public: ...\n")
    source = installed_modules / "example_b.py"
    source.write_text(source.read_text() + "import example_a_aux.facade\n")
    info = installed_modules / "example_a-1.0.dist-info"
    (info / "RECORD").write_text(
        "example_a.py,,\nexample_a_aux/__init__.py,,\n"
        "example_a_aux/facade.py,,\n"
    )
    (installed_modules / "example_b-1.0.dist-info/RECORD").write_text(
        "example_b.py,,\n"
    )
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert '"source:example_b" -> "source:example_a_aux.facade"' in output
    assert "possible facade violation" in output


def test_invalid_record_is_left_unclassified(installed_modules: Path) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info"
    (info / "RECORD").write_bytes(b"\xff")

    # when
    result = source_boundaries({"example-a": Distribution.at(info)})

    # then
    assert not result.owners
    assert not result.facades


def test_invalid_entry_point_metadata_is_left_unclassified(
    installed_modules: Path,
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info"
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules]\na = example_a:Public\n"
        "[fastsprout.implementations] extra\na = example_a:module\n"
    )

    # when
    result = source_boundaries({"example-a": Distribution.at(info)})

    # then
    assert not result.owners
    assert not result.facades


def test_recorded_package_is_identified(installed_modules: Path) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info"
    package = installed_modules / "example_a"
    package.mkdir()
    (package / "__init__.py").touch()
    (package / "facade.pyi").touch()
    (package / "data.json").touch()
    (package / "bad-name.py").touch()
    (installed_modules / "type_only.pyi").touch()
    (info / "RECORD").write_text(
        "example_a/__init__.py,,\nexample_a/facade.pyi,,\n"
        "example_a/data.json,,\nexample_a/bad-name.py,,\n../../outside.py,,\n"
        "type_only.pyi,,\n"
    )

    # when
    result = source_boundaries({"example-a": Distribution.at(info)})

    # then
    assert result.packages == {"example_a"}
    assert result.owners == {
        "example_a": {"example-a"},
        "example_a.facade": {"example-a"},
        "type_only": {"example-a"},
    }
    assert result.roots == {"example-a": {"example_a"}}
