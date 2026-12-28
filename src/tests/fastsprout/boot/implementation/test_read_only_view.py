"""Open a read-only record from the row cursor and return to the same selection."""

import pytest

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.tui import (
    TUI,
    ComposeResult,
    Horizontal,
    TUIApp,
    View,
)
from fastsprout.interfaces.tui.implementation.crud import Records
from fastsprout.interfaces.tui.implementation.dialogs import Detail
from fastsprout.interfaces.tui.implementation.form import RequestForm
from fastsprout.modular import Module
from fastsprout.testing.data import TestSQLite

from .test_views import CommunityFacade, LibraryFacade, VolumeEntity


class ReadOnly(View):
    def compose(self) -> ComposeResult:
        books = self.get(LibraryFacade).books
        yield Horizontal()
        yield books.list
        yield books.get


async def test_explicit_operations() -> None:
    class LibraryApp(TUIApp):
        def render_result(self, value: object) -> str:
            return f"Book details {value}"

    terminal = TUI(ReadOnly, vim=True, app=LibraryApp)
    terminal.include(Module(LibraryFacade))
    async with (
        TestSQLite(VolumeEntity),
        Boot(terminal).action_scope(terminal) as actions,
    ):
        app = terminal.build(actions)
        async with app.run_test() as pilot:
            grid = app.query_one(Records)
            assert app.view
            with pytest.raises(FastSproutError, match="Include the module"):
                app.view.get(CommunityFacade)
            assert grid.operations == {"list", "get"}
            assert set(grid.choices()) == {"f5"}
            books = app.view.get(LibraryFacade).books
            for title in ("First", "Second"):
                await books.create(books.create_schema(title=title))
            grid.details.display = False
            grid.table.cursor_type = "row"
            await pilot.press("f5", "j")
            assert "2/2" in str(grid.controls.content)
            await pilot.press("enter")
            assert isinstance(app.screen, Detail)
            assert str(grid.details.content).startswith("Book details")
            assert "Second" in str(grid.details.content)
            await pilot.press("escape")
            assert grid.table.cursor_row == 1
            await pilot.press("a", "d", "d")
            assert not isinstance(app.screen, RequestForm)
