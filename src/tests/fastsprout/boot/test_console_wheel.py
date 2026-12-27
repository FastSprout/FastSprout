"""Install the example wheel and exercise both modes of one command offline."""

import os
import subprocess
import sys
from importlib.metadata import distributions
from pathlib import Path

import pytest

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.cli import CLI
from fastsprout.interfaces.common import Console
from fastsprout.interfaces.tui import TUI, TUIApp
from fastsprout.modular import Module

PROJECT = Path(__file__).resolve().parents[4] / "examples/boot/warehouse"


def test_console_wheel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    subprocess.run(
        ["uv", "build", "--offline", "--wheel", PROJECT, "--out-dir", tmp_path],
        check=True,
    )
    (wheel,) = tmp_path.glob("warehouse-*.whl")
    target = tmp_path / "installed"
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--offline",
            "--no-deps",
            "--python",
            sys.executable,
            "--target",
            target,
            wheel,
        ],
        check=True,
    )
    (package,) = distributions(path=[str(target)])
    assert set(package.entry_points.names) == {"warehouse"}
    command = target / (
        "Scripts/warehouse.exe" if os.name == "nt" else "bin/warehouse"
    )
    result = subprocess.run(
        [command, "stock", "--item", "pen"],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(target)},
        check=True,
        text=True,
        capture_output=True,
    )
    assert result.stdout.strip() == '{"available":12}'

    opened: list[TUIApp] = []

    async def drive(app: TUIApp) -> None:
        opened.append(app)
        async with app.run_test() as pilot:
            app.prompt.value = "/stock --item pen"
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            assert any("12" in line.text for line in app.history.lines)

    monkeypatch.syspath_prepend(str(target))
    monkeypatch.setattr(TUIApp, "run_async", drive)
    monkeypatch.setattr(sys, "argv", ["warehouse"])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    package.entry_points["warehouse"].load()()
    assert len(opened) == 1


def test_console_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    cli, tui = CLI(), TUI()
    console = Console(cli, tui)
    console.include(Module.from_namespace(__name__))
    assert len(console.modules) == 1
    assert console.modules == cli.modules == tui.modules
    monkeypatch.setattr(sys, "argv", ["warehouse"])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    assert console.select_interfaces() == (cli,)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: False)
    assert console.select_interfaces() == (cli,)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    assert console.select_interfaces() == (tui,)
    monkeypatch.setattr(sys, "argv", ["warehouse", "--help"])
    assert console.select_interfaces() == (cli,)
    with pytest.raises(FastSproutError, match="only one terminal"):
        Boot(console, CLI())
    with pytest.raises(FastSproutError, match=r"Console\.include"):
        Console(cli, TUI()).select_interfaces()
