"""Run a shared CLI and TUI declaration in separate Boot modes."""

from collections.abc import AsyncIterator

import pytest

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.interfaces.tui import TUI, ComposeResult, TUIApp, View, tui
from fastsprout.modular import Module

trace: list[str] = []


async def session() -> AsyncIterator[None]:
    trace.append("open")
    try:
        yield
    finally:
        trace.append("close")


class StockSchema(BaseSchema):
    quantity: int


@cli
@tui
class StockService:
    @action
    async def count(self, audit: None = Depends(session)) -> StockSchema:
        trace.append("count")
        return StockSchema(quantity=4)


@cli
@tui
async def ping() -> StockSchema:
    return StockSchema(quantity=1)


class Warehouse(TUIApp):
    TITLE = "Warehouse"


async def test_boot_terminal_modes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def drive(app: Warehouse) -> None:
        assert app.title == "Warehouse"
        async with app.run_test() as pilot:
            await pilot.press("/", "s", "enter")
            await pilot.pause()
            assert any("Quantity" in line.text for line in app.history.lines)
            await pilot.press("/", "p", "enter")
            await pilot.pause()
            assert any("1" in line.text for line in app.history.lines)

    trace.clear()
    monkeypatch.setattr(Warehouse, "run_async", drive)
    terminal = TUI(app=Warehouse)
    command = CLI(args=["stock"])
    terminal.include(Module.from_namespace(__name__))
    command.include(*terminal.modules)
    await Boot(terminal).run()
    assert trace == ["open", "count", "close"]
    await Boot(command).run()
    assert trace == ["open", "count", "close"] * 2
    assert capsys.readouterr().out.strip() == '{"quantity":4}'


def test_terminal_ownership() -> None:
    with pytest.raises(FastSproutError, match="only one terminal"):
        Boot(CLI(), TUI())


class PingView(View):
    BINDINGS = (("f6", ping, "Ping"),)

    def compose(self) -> ComposeResult:
        yield ping


async def test_namespace_view() -> None:
    terminal = TUI(PingView)
    terminal.include(Module.from_namespace(__name__))
    async with Boot(terminal).action_scope(terminal) as actions:
        app = terminal.build(actions)
        async with app.run_test() as pilot:
            assert list(app.commands) == ["/ping"]
            await pilot.press("f6")
            await pilot.pause()
            assert any("1" in line.text for line in app.history.lines)
