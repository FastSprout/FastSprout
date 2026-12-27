"""Run a view against its active modules with Textual's headless pilot."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from textual.pilot import Pilot

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.common.protocols.moduleable import SelectedModule
from fastsprout.interfaces.tui import TUI, TUIApp, View
from fastsprout.testing.actions.samples import generic_model
from fastsprout.testing.core import pytest

__all__ = ["BaseTestTUI"]


@pytest.mark.asyncio
class BaseTestTUI[V: View]:
    """Supply the modules used by the view in the test class."""

    modules: tuple[SelectedModule, ...] = ()
    vim: bool = False

    @asynccontextmanager
    async def session(self) -> AsyncIterator[tuple[TUIApp, Pilot[None]]]:
        view = generic_model(type(self), BaseTestTUI)
        if view is None or not issubclass(view, View):
            raise FastSproutError("Use BaseTestTUI[YourView]")
        terminal = TUI(view, vim=self.vim)
        terminal.include(*self.modules)
        async with Boot(terminal).action_scope(terminal) as actions:
            app = terminal.build(actions)
            async with app.run_test() as pilot:
                yield app, pilot

    async def test_view_navigation(self) -> None:
        async with self.session() as (app, pilot):
            assert app.focused is not None
            await pilot.press("tab", "shift+tab")
            assert app.focused is not None
        assert app.pending is None
