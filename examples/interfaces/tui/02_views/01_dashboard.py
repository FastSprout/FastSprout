"""Compose two active facades in a split view.

Save as dashboard.py and run `fastsprout boot run --application dashboard:boot`.
Press F6 for today's dispatch count or Tab to focus the other panel.
"""

import asyncio

from fastsprout.actions import Service, action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.tui import (
    TUI,
    ComposeResult,
    Horizontal,
    TUIApp,
    View,
)
from fastsprout.modular import Facade, Module


class CountSchema(BaseSchema):
    count: int


class DispatchService(Service):
    @action
    async def today(self) -> CountSchema:
        return CountSchema(count=12)


class ReturnsService(Service):
    @action
    async def pending(self) -> CountSchema:
        return CountSchema(count=3)


class ShippingFacade(Facade):
    dispatch: DispatchService


class SupportFacade(Facade):
    returns: ReturnsService


class Panels(Horizontal):
    def on_mount(self) -> None:
        self.border_title = "Operations"


class OperationsApp(TUIApp):
    def on_ready(self) -> None:
        self.theme = "textual-light"
        self.query_one(Panels).styles.border = (
            "round",
            self.current_theme.primary,
        )


class Dashboard(View):
    BINDINGS = (("f6", DispatchService.today, "Dispatches"),)

    def compose(self) -> ComposeResult:
        with Panels():
            yield ShippingFacade
            yield self.get(SupportFacade).returns


terminal = TUI(Dashboard, app=OperationsApp)
terminal.include(Module(ShippingFacade), Module(SupportFacade))
boot = Boot(terminal)


async def preview() -> None:
    async with boot.action_scope(terminal) as actions:
        app = terminal.build(actions)
        async with app.run_test() as pilot:
            assert app.theme == "textual-light"
            assert app.query_one(Panels).border_title == "Operations"
            await pilot.press("f6")
            await pilot.pause()
            print(*app.commands)
            print(*(line.text for line in app.history.lines), sep="\n")


if __name__ == "__main__":
    asyncio.run(preview())
