"""Drive real Boot-owned services through the terminal."""

import asyncio
from typing import cast

import pytest

from fastsprout.actions import DataS, Service, action
from fastsprout.boot import Boot
from fastsprout.core import UUID, BaseSchema, FastSproutError, Field, ReadField
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.cli import cli
from fastsprout.interfaces.tui import TUI, ComposeResult, Horizontal, View
from fastsprout.interfaces.tui.implementation.crud import Records
from fastsprout.interfaces.tui.implementation.form import RequestForm
from fastsprout.interfaces.tui.implementation.records import write_model
from fastsprout.interfaces.tui.implementation.view import (
    components,
    select_operation,
    shortcuts,
)
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.tui import BaseTestTUI


class VolumeEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str]


class VolumeFilterSchema(BaseSchema):
    title: str | None = None


class VolumesService(DataS[VolumeEntity]):
    filter_schema: type[BaseSchema] | None = VolumeFilterSchema


class LibraryFacade(Facade):
    books: VolumesService


class WelcomeSchema(BaseSchema):
    message: str


@cli
class ReadersService:
    @action
    async def greet(self) -> WelcomeSchema:
        return WelcomeSchema(message="Welcome")


class CommunityService(Service):
    readers: ReadersService

    def __init__(self) -> None:
        self.readers = ReadersService()


class CommunityFacade(Facade):
    community: CommunityService


class Community(View):
    BINDINGS = (("f6", ReadersService.greet, "Greet"),)

    def compose(self) -> ComposeResult:
        yield CommunityFacade


class TestCommunity(BaseTestTUI[Community]):
    modules = (Module(CommunityFacade),)

    async def test_nested_action(self) -> None:
        async with self.session() as (app, pilot):
            assert list(app.commands) == ["/community readers greet"]
            await pilot.press(":", "escape", "shift+tab", "shift+tab", "enter")
            await pilot.pause()
            await pilot.press("shift+tab", "shift+tab")
            await pilot.press("f6")
            await pilot.pause()
            assert any("Welcome" in line.text for line in app.history.lines)


class Library(View):
    BINDINGS = (("f4", VolumesService.create, "New title"),)

    def compose(self) -> ComposeResult:
        with Horizontal():
            yield LibraryFacade
            yield Community()


async def test_crud() -> None:
    terminal = TUI(Library, vim=True)
    terminal.include(Module(LibraryFacade), Module(CommunityFacade))
    async with (
        TestSQLite(VolumeEntity),
        Boot(terminal).action_scope(terminal) as actions,
    ):
        app = terminal.build(actions)
        async with app.run_test(size=(140, 38)) as pilot:
            grid = app.query_one(Records)
            assert grid.table.has_focus
            assert "New title" in str(grid.controls.content)
            await pilot.press("i", "f5", "?", "enter")
            await pilot.press("f4", "d", "d", "enter", "a", "b", "enter")
            assert len(grid.rows) == 2
            await pilot.press("g", "g", "j", "k", "l", "h", "G")
            assert grid.table.cursor_row == 1
            await pilot.press("g", "g", "i", "z", "enter")
            assert "z" in [row.model_dump()["title"] for row in grid.rows]
            await pilot.press("/", "b", "enter")
            assert grid.table.cursor_row == 1
            await pilot.press("n", "N", "/", "escape", "?", "escape")
            assert grid.table.has_focus
            await pilot.press("d", "d", "escape")
            assert len(grid.rows) == 2
            await pilot.press("d", "d", "down", "enter")
            assert len(grid.rows) == 1
            await pilot.press("f", "z", "enter")
            assert len(grid.rows) == 1
            await pilot.press("v", "x", "down", "enter")
            assert not grid.rows, str(grid.controls.content)


class ReadOnly(View):
    def compose(self) -> ComposeResult:
        books = self.get(LibraryFacade).books
        yield Horizontal()
        yield books.list
        yield books.get


async def test_explicit_operations() -> None:
    terminal = TUI(ReadOnly, vim=True)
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
            await pilot.press("a", "d", "d")
            assert not isinstance(app.screen, RequestForm)


def test_missing_boot() -> None:
    with pytest.raises(FastSproutError, match="active Boot"):
        TUI(Library).build(())


class Duplicate(View):
    BINDINGS = (
        ("a", VolumesService.create, "Add"),
        ("a", VolumesService.delete, "Remove"),
    )


async def test_view_declaration_errors() -> None:
    with pytest.raises(FastSproutError, match="application root"):
        TUI(cast(type[View], VolumesService))
    with pytest.raises(FastSproutError, match="duplicate shortcut"):
        shortcuts(Duplicate())
    missing: BaseTestTUI[Library] = BaseTestTUI()
    with pytest.raises(FastSproutError, match="BaseTestTUI"):
        async with missing.session():
            pytest.fail("A concrete view must be supplied")


async def test_bulk_and_paging() -> None:
    terminal = TUI(View, vim=True)
    terminal.include(Module(LibraryFacade), Module(CommunityFacade))
    async with (
        TestSQLite(VolumeEntity),
        Boot(terminal).action_scope(terminal) as actions,
    ):
        app = terminal.build(actions)
        async with app.run_test(size=(122, 36)) as pilot:
            grid = app.query_one(Records)
            assert app.view
            with pytest.raises(FastSproutError, match="Unknown view component"):
                list(select_operation(None, app.view, True))
            with pytest.raises(FastSproutError, match="included facade"):
                list(components(ReadersService(), app.view, {}, False))
            grid.page_size = 1
            await pilot.press("c")
            assert isinstance(app.screen, RequestForm)
            app.screen.fields["items"].value = '[{"title":"Z"},{"title":"A"}]'
            await pilot.press("enter")
            assert len(grid.rows) == 2, str(grid.controls.content)
            await pilot.press("]", "v", "[", "v")
            assert len(grid.marked) == 2
            await pilot.press("b", "y", "enter")
            assert [row.model_dump()["title"] for row in grid.rows] == [
                "y",
                "y",
            ]
            await pilot.press("/", "q", "enter")
            assert "No match" in str(grid.controls.content)
            await pilot.click(grid.table, offset=(2, 0))
            await pilot.pause()
            assert grid.order
            assert write_model(grid.service, "bulk_upsert").model_validate(
                {"items": [{"title": "Book"}]}
            )


async def test_recover_from_backend_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def unavailable(*args: object, **kwargs: object) -> None:
        raise FastSproutError("Offline")

    terminal = TUI(View, vim=True)
    terminal.include(Module(LibraryFacade))
    async with (
        TestSQLite(VolumeEntity),
        Boot(terminal).action_scope(terminal) as actions,
    ):
        app = terminal.build(actions)
        async with app.run_test() as pilot:
            grid = app.query_one(Records)
            with monkeypatch.context() as patch:
                patch.setattr(grid.service, "list", unavailable)
                await grid.load()
                assert "Offline" in str(grid.controls.content)
                patch.setattr(grid.service, "create", unavailable)
                await pilot.press("a", "x", "enter")
                assert isinstance(app.screen, RequestForm)
                assert app.screen.fields["title"].value == "x"
            await pilot.press("enter")
            assert len(grid.rows) == 1
            monkeypatch.setattr(grid.service, "get", unavailable)
            await grid.show_detail(grid.selected)
            assert "Offline" in str(grid.details.content)
            await grid.invoke("get")
            await pilot.press("escape")
            grid.operations = frozenset()
            await grid.invoke("delete")
            await grid.load()
            await grid.show_detail(None)
            assert not grid.choices()
            monkeypatch.setattr(grid.service, "create_schema", WelcomeSchema)
            assert write_model(grid.service, "create") is WelcomeSchema
            monkeypatch.setattr(grid.service, "create_schema", int)
            with pytest.raises(FastSproutError, match="Pydantic"):
                write_model(grid.service, "create")


class ArchiveFacade(Facade):
    books: VolumesService


async def test_independent_selection_and_obsolete_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    terminal = TUI(View, vim=True)
    terminal.include(Module(LibraryFacade), Module(ArchiveFacade))
    async with (
        TestSQLite(VolumeEntity),
        Boot(terminal).action_scope(terminal) as actions,
    ):
        app = terminal.build(actions)
        async with app.run_test(size=(110, 45)) as pilot:
            first, second = app.query(Records)
            assert first.service is not second.service
            await pilot.press("a", "a", "enter", "a", "b", "enter")
            await second.load()
            assert first.keys == second.keys
            await pilot.press("j", "enter", "escape")
            assert first.table.has_focus
            assert first.selected != second.selected
            await first.show_detail([])
            assert "Invalid record" in str(first.details.content)
            previous = first.selected
            ready = asyncio.Event()

            async def delay(key: object) -> VolumeEntity:
                await ready.wait()
                return VolumeEntity(title="Stale")

            monkeypatch.setattr(first.service, "get", delay)
            pending = asyncio.create_task(first.show_detail(previous))
            await asyncio.sleep(0)
            first.table.move_cursor(row=0)
            first.details.update("Current")
            ready.set()
            await pending
            assert first.details.content == "Current"
