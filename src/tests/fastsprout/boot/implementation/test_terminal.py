"""Dispatch CLI commands through the selected Boot application."""

import asyncio
import sys
from collections.abc import AsyncIterator

import pytest
from pydantic_settings import BaseSettings
from typer.testing import CliRunner

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.boot.cli import boot
from fastsprout.core import BaseSchema, Depends, PositiveInt
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.modular import Facade, Module


class CountSchema(BaseSchema):
    count: PositiveInt


calls: list[str] = []


async def audit() -> AsyncIterator[None]:
    calls.append("start")
    try:
        yield
    finally:
        calls.append("stop")


@cli
class ReportsService:
    @action
    async def render(
        self, request: CountSchema, log: None = Depends(audit)
    ) -> CountSchema:
        calls.append("render")
        return request

    @action
    async def inspect(self) -> None:
        calls.append(str(id(asyncio.get_running_loop())))


def application(*args: str) -> Boot:
    terminal = CLI(args=args or None)
    terminal.include(Module.from_namespace(__name__))
    return Boot(terminal)


project = application()


async def test_active_loop() -> None:
    calls.clear()
    await application("reports", "inspect").run()
    assert calls == [str(id(asyncio.get_running_loop()))]


def test_boot_command() -> None:
    calls.clear()
    args = [
        "boot",
        "run",
        "--application",
        f"{__name__}:project",
        "--",
        "reports",
        "render",
        "--count",
    ]
    runner = CliRunner()
    result = runner.invoke(boot, [*args, "2"])
    assert result.exit_code == 0, result.exception
    assert result.stdout.strip() == '{"count":2}'
    assert calls == ["start", "render", "stop"]
    result = runner.invoke(boot, [*args, "0"])
    assert result.exit_code == 2, result.exception
    assert "--count" in result.stderr
    assert calls == ["start", "render", "stop"]


def test_public_help_without_activation(
    capsys: pytest.CaptureFixture[str],
) -> None:
    class CatalogFacade(Facade):
        """Check stock in the public catalog."""

    module = Module(CatalogFacade)
    terminal = CLI()
    terminal.include(module)
    assert terminal.__help__() == module.__help__() == CatalogFacade.__help__()
    for target in (CatalogFacade, module, terminal):
        help(target)
        assert "Check stock in the public catalog." in capsys.readouterr().out
    assert "Run one command" in str(CLI.__doc__)


async def test_custom_facade_help(capsys: pytest.CaptureFixture[str]) -> None:
    class CatalogFacade(Facade):
        @classmethod
        def __help__(cls) -> str:
            return "Browse the catalog."

    terminal = CLI(args=["--help"])
    terminal.include(Module(CatalogFacade))
    await terminal.run_actions([])
    assert "Browse the catalog." in capsys.readouterr().out


def test_namespace_help(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    namespace = Module.from_namespace(__name__, BaseSettings)
    terminal = CLI()
    terminal.include(namespace)
    assert terminal.__help__() == __doc__
    monkeypatch.setattr(
        sys.modules[__name__], "__help__", lambda: "Run reports.", raising=False
    )
    assert terminal.__help__() == "Run reports."
    help(namespace)
    assert "Run reports." in capsys.readouterr().out
    assert (
        Module.from_namespace("unloaded_package").__help__()
        == "unloaded_package"
    )
