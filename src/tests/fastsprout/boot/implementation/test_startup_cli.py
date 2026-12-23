"""Run selected application modes through the Boot CLI."""

import asyncio
import sys
from collections.abc import Iterable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastsprout.actions.action import FunctionAction
from fastsprout.boot import Boot
from fastsprout.boot.cli import boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.common import BoundAction
from fastsprout.modular import Module

from .conftest import load_installed_module
from .test_action_delivery import Capture, Catalog, Settings
from .test_discovery_regressions import AdapterWithoutFacadeLookup


def test_cli_runs_two_interfaces_with_shared_activation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    module = Module(Catalog, Settings(label="shared"))
    first, second = Capture(), Capture()
    first.include(module)
    second.include(module)
    monkeypatch.setattr(
        sys.modules[__name__],
        "modes",
        {"both": Boot(first, second)},
        raising=False,
    )

    # when
    result = CliRunner().invoke(
        boot,
        ["boot", "run", "--application", f"{__name__}:modes", "--mode", "both"],
    )

    # then
    assert result.exit_code == 0, result.output
    assert first.values == second.values == ["shared", "shared"]
    assert (
        first.actions[0].groups[0].identity
        == second.actions[0].groups[0].identity
    )


def test_cli_preserves_adapter_failures_and_closes_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    class Failing(Capture):
        async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
            await super().run_actions(actions)
            raise FastSproutError("adapter failed")

    adapter = Failing()
    adapter.include(Module(Catalog, Settings(label="shared")))
    monkeypatch.setattr(
        sys.modules[__name__], "modes", {"fail": Boot(adapter)}, raising=False
    )

    # when
    result = CliRunner().invoke(
        boot,
        ["boot", "run", "--application", f"{__name__}:modes", "--mode", "fail"],
    )

    # then
    assert isinstance(result.exception, BaseExceptionGroup)
    assert "adapter failed" in str(result.exception.exceptions[0])
    action_handle = adapter.actions[0].action
    assert isinstance(action_handle, FunctionAction)
    with pytest.raises(FastSproutError, match="activation is closed"):
        asyncio.run(action_handle())


@pytest.mark.parametrize("existing_path", [False, True])
@pytest.mark.parametrize("change", ["remove", "prepend"])
def test_cli_preserves_search_path_changed_by_application(
    monkeypatch: pytest.MonkeyPatch, existing_path: bool, change: str
) -> None:
    # given
    project = str(Path.cwd())
    original = [entry for entry in sys.path if entry != project]
    if existing_path:
        original.insert(0, project)
    monkeypatch.setattr(sys, "path", original.copy())

    class ChangeProjectPath(Capture):
        async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
            if change == "remove":
                sys.path.remove(project)
            else:
                sys.path.insert(0, project)

    adapter = ChangeProjectPath()
    adapter.include(Module(Catalog, Settings(label="shared")))
    monkeypatch.setattr(
        sys.modules[__name__], "application", Boot(adapter), raising=False
    )

    # when
    result = CliRunner().invoke(
        boot, ["boot", "run", "--application", f"{__name__}:application"]
    )

    # then
    assert result.exit_code == 0, result.output
    assert sys.path == (
        [project, *original] if change == "prepend" else original
    )
    if change == "prepend":
        assert sys.path[0] is project


def test_cli_starts_selected_module_dependencies(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")
    adapter = AdapterWithoutFacadeLookup(second.module)
    monkeypatch.setattr(
        sys.modules[__name__],
        "modes",
        {"consumer": Boot(adapter)},
        raising=False,
    )

    # when
    result = CliRunner().invoke(
        boot,
        [
            "boot",
            "run",
            "--application",
            f"{__name__}:modes",
            "--mode",
            "consumer",
        ],
    )

    # then
    assert result.exit_code == 0, result.output
    assert adapter.modules == (second.module,)
    assert first.events == ["open", "init", "close"]
    assert second.events == ["configured"]
