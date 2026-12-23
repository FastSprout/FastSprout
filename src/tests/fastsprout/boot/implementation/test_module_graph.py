"""Render declared module dependencies without activating them."""

import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastsprout.boot import Boot
from fastsprout.boot.cli import boot
from fastsprout.boot.implementation.discovery import ModuleGraph
from fastsprout.boot.implementation.module_graph import (
    dependency_reference,
    module_diagram,
    module_graph,
)
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module


def test_module_graph_is_deterministic_and_does_not_activate_modules(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class LocalFacade(Facade): ...

    first = load_installed_module("example_a")
    second = load_installed_module("example_b")
    api = Rest()
    api.include(
        second.module, Module(LocalFacade), Module.from_namespace("example_app")
    )

    def reject_execution(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("Adapter must not run while inspecting modules")

    monkeypatch.setattr(api, "run_actions", reject_execution)

    first_graph = module_graph(Boot(api))
    second_graph = module_graph(Boot(api))

    assert first_graph == second_graph
    assert (
        '"distribution:example-b" -> "distribution:example-a" '
        '[label="observed source import"];' in first_graph
    )
    assert '"namespace:example_app" [label="example_app"];' in first_graph
    assert (
        f'"facade:{LocalFacade.__module__}.{LocalFacade.__qualname__}"'
        in first_graph
    )
    assert first.events == second.events == []
    assert "`example-b` -> `example-a`" in dependency_reference(Boot(api))
    diagram = module_diagram(Boot(api))
    assert "n1 --> n0" in diagram
    assert "&lt;locals&gt;" in diagram


def test_empty_graph_does_not_render_a_diagram() -> None:
    assert module_diagram(Boot()) == ""
    assert "No declared dependencies found" in dependency_reference(Boot())


def test_cli_graph_runs_without_the_application_environment(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (installed_modules / "graph_app.py").write_text(
        "import os\nassert 'PRIVATE_TOKEN' not in os.environ\n"
        "assert not os.path.exists('.env')\n"
        "from fastsprout.boot import Boot\n"
        "from fastsprout.interfaces.rest import Rest\n"
        "from example_b import module\n"
        "api = Rest()\napi.include(module)\napp = Boot(api)\n"
    )
    (installed_modules / ".env").write_text("PRIVATE_TOKEN=dotenv-secret\n")
    monkeypatch.setenv("PRIVATE_TOKEN", "secret")
    monkeypatch.chdir(installed_modules)
    command = ["boot", "graph", "--application", "graph_app:app"]

    first = CliRunner().invoke(boot, command)
    second = CliRunner().invoke(boot, command)

    assert first.exit_code == second.exit_code == 0, first.output
    assert first.output == second.output
    assert (
        '"distribution:example-b" -> "distribution:example-a" '
        '[label="observed source import"];' in first.output
    )
    assert "secret" not in first.output
    assert not (installed_modules / "docs").exists()


def test_cli_graph_reports_a_missing_distribution_without_starting_modules(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    metadata = installed_modules / "example_a-1.0.dist-info/METADATA"
    metadata.write_text(
        metadata.read_text() + "Requires-Dist: fsgraph-absent-dist>=1\n"
    )
    source = installed_modules / "example_b.py"
    source.write_text(
        source.read_text().replace(
            "events.append('configured')",
            "raise RuntimeError('module started')",
        )
    )
    dependency = installed_modules / "example_a.py"
    dependency.write_text(
        dependency.read_text().replace(
            "events.append('open')", "raise RuntimeError('module started')"
        )
    )
    (installed_modules / "missing_app.py").write_text(
        "from fastsprout.boot import Boot\n"
        "from fastsprout.interfaces.rest import Rest\n"
        "from example_b import module\n"
        "api = Rest()\napi.include(module)\napp = Boot(api)\n"
    )
    monkeypatch.chdir(installed_modules)

    # when
    result = CliRunner().invoke(
        boot, ["boot", "graph", "--application", "missing_app:app"]
    )

    # then
    assert result.exit_code != 0
    assert "Missing required" in result.output
    assert "distribution fsgraph-absent-dist" in result.output
    assert "module started" not in result.output


def test_distinct_inline_facades_with_the_same_name_remain_distinct() -> None:
    def create_facade() -> type[Facade]:
        class LocalFacade(Facade): ...

        return LocalFacade

    first, second = create_facade(), create_facade()
    api = Rest()
    api.include(Module(first), Module(second))

    graph = module_graph(Boot(api))

    label = f"{first.__module__}.{first.__qualname__}"
    assert graph.count(f'[label="{label}"]') == 2
    assert f'"facade:{label}#2"' in graph
    assert graph == module_graph(Boot(api))


def test_dependency_cycle_is_reported_without_starting_modules(
    installed_modules: Path,
) -> None:
    metadata = installed_modules / "example_a-1.0.dist-info/METADATA"
    metadata.write_text(metadata.read_text() + "Requires-Dist: example-b>=1\n")
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")
    api = Rest()
    api.include(second.module)

    graph = module_graph(Boot(api))

    assert '"distribution:example-a" -> "distribution:example-b"' in graph
    assert '"distribution:example-b" -> "distribution:example-a"' in graph
    assert "Declared dependency cycle:" in graph
    assert graph == module_graph(Boot(api))
    assert "`example-a` -> `example-b`" in dependency_reference(Boot(api))
    assert "n0 --> n1" in module_diagram(Boot(api))
    with pytest.raises(FastSproutError, match="Cyclic module dependencies"):
        ModuleGraph((second.module,)).order()

    assert first.events == second.events == []


def test_module_graph_reports_a_self_dependency(
    installed_modules: Path,
) -> None:
    # given
    metadata = installed_modules / "example_a-1.0.dist-info/METADATA"
    metadata.write_text(metadata.read_text() + "Requires-Dist: example-a>=1\n")
    selected = load_installed_module("example_a")
    api = Rest()
    api.include(selected.module)

    # when
    graph = module_graph(Boot(api))

    # then
    assert "Declared dependency cycle: example-a -> example-a" in graph
    with pytest.raises(FastSproutError, match="Cyclic module dependencies"):
        ModuleGraph((selected.module,)).order()
    assert selected.events == []


def test_cli_rejects_invalid_worker_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def malformed(
        command: list[str], **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        Path(command[5]).write_text("[]")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", malformed)
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        boot, ["boot", "graph", "--application", "unused:app"]
    )

    assert result.exit_code != 0
    assert "Invalid module graph output" in result.output


def test_graph_worker_writes_a_graph(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "graph_worker_app.py").write_text(
        "from fastsprout.boot import Boot\napp = Boot()\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(sys, "path", sys.path.copy())
    output = tmp_path / "graph.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "worker",
            "graph_worker_app:app",
            "",
            str(output),
            json.dumps([str(tmp_path)]),
            "graph",
            "true",
            "false",
        ],
    )

    runpy.run_module(
        "fastsprout.boot.implementation.graph_worker", run_name="__main__"
    )

    assert json.loads(output.read_text()) == "digraph modules {\n}\n"
