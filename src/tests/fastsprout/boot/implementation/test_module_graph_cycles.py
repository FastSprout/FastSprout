"""Report all cyclic regions of the observed import graph."""

from itertools import pairwise
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastsprout.boot.cli import boot
from fastsprout.boot.implementation.cycle_regions import cycle_regions
from fastsprout.boot.implementation.source_graph import source_graph


def test_distinct_and_overlapping_cycles_are_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    package = tmp_path / "cycle_regions"
    package.mkdir()
    (package / "__init__.py").touch()
    sources = {
        "a": "from . import b, c\n",
        "b": "from . import a\n",
        "c": "from . import a\n",
        "d": "from . import e\n",
        "e": "from . import d\n",
        "outside": "from . import a, d\n",
    }
    for name, content in sources.items():
        (package / f"{name}.py").write_text(content)
    monkeypatch.syspath_prepend(str(tmp_path))

    # when
    first = source_graph({"cycle_regions"})
    second = source_graph({"cycle_regions"})
    diagnostics = [line for line in first if "Source import cycle:" in line]

    # then
    assert first == second
    assert len(diagnostics) == 2
    assert all(f"cycle_regions.{name}" in diagnostics[0] for name in "abc")
    assert all(f"cycle_regions.{name}" in diagnostics[1] for name in "de")
    assert "cycle_regions.outside" not in "\n".join(diagnostics)


def test_long_import_cycle_does_not_depend_on_python_recursion_limit() -> None:
    # given
    count = 1500
    graph = {str(index): [str((index + 1) % count)] for index in range(count)}

    # when
    regions = cycle_regions(graph)

    # then
    assert len(regions) == 1
    members, path = regions[0]
    assert len(members) == count
    assert len(path) == count + 1
    assert path[0] == path[-1]
    assert all(target in graph[source] for source, target in pairwise(path))


def test_cycle_regions_include_explicit_self_dependencies() -> None:
    # given
    graph = {"self": ["self"], "other": []}

    # when
    regions = cycle_regions(graph)

    # then
    assert regions == [(("self",), ("self", "self"))]


def test_cycle_regions_are_stable_across_cli_workers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    package = tmp_path / "cycle_cli"
    package.mkdir()
    (package / "__init__.py").touch()
    for source, target in (("a", "b"), ("b", "a"), ("c", "d"), ("d", "c")):
        (package / f"{source}.py").write_text(f"from . import {target}\n")
    (tmp_path / "app.py").write_text(
        "from fastsprout.boot import Boot\n"
        "from fastsprout.modular import Module\n"
        "class Adapter:\n"
        "    modules = (Module.from_namespace('cycle_cli'),)\n"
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
    assert first.output.count("Source import cycle:") == 2
