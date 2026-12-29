"""Use the same DataS service from a terminal and a network worker."""

from json import loads
from unittest.mock import patch

import pytest

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import (
    UUID,
    DependencyInjector,
    FastSproutError,
    Field,
    ReadField,
)
from fastsprout.data import DataR, provide_datar
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.interfaces.common import all_in
from fastsprout.interfaces.common.groups import includes
from fastsprout.interfaces.common.implementation.endpoint import endpoints
from fastsprout.interfaces.common.implementation.views import ViewActions
from fastsprout.interfaces.events.adapter import Events
from fastsprout.interfaces.grpc import grpc
from fastsprout.interfaces.grpc.implementation.adapter import descriptors
from fastsprout.interfaces.grpc.implementation.schema import contracts
from fastsprout.interfaces.mcp import MCP, mcp
from fastsprout.interfaces.rest import REST, rest
from fastsprout.interfaces.tui import TUI, View, tui
from fastsprout.interfaces.tui.implementation.commands import discover
from fastsprout.interfaces.tui.implementation.crud import Records
from fastsprout.interfaces.tui.implementation.view import components
from fastsprout.interfaces.web import web
from fastsprout.modular import Facade, Module
from fastsprout.modular.implementation.exposure import actions
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestREST


class ShelfBookEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str]


@all_in
class BooksService(DataS[ShelfBookEntity]): ...


class Catalog(Facade):
    books: BooksService


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


async def test_shared_operations() -> None:
    selected = tuple(
        action._replace(module_name="catalog")
        for action in actions(BooksService())
    )
    assert len(selected) == len({action.name for action in selected}) == 10
    session = Events().session()
    with patch.object(session.bus, "subscribe") as subscribe:
        session.register(selected)
        subscribe.assert_not_called()
    assert "/books bulk-create" in discover(selected)
    tools = await MCP().server(selected).list_tools()
    assert {tool.name for tool in tools} == {
        "catalog.books." + action.name.replace("_", "-") for action in selected
    }
    pool = descriptors(contracts(tuple(endpoints(selected, grpc, "grpc"))))
    service = pool.FindServiceByName("catalog.v0.BooksService")
    assert len(service.methods) == 10
    assert (
        service.methods_by_name["List"].output_type.name
        == "ShelfBookEntityReadPage"
    )


async def test_terminal_and_web_share_records(
    capsys: pytest.CaptureFixture[str],
) -> None:
    async with (
        TestSQLite(ShelfBookEntity),
        Module(Catalog, configure=configure) as catalog,
    ):
        selected = tuple(actions(catalog.books))
        await CLI(args=["books", "create", "--title", "Dune"]).run_actions(
            selected
        )
        book = loads(capsys.readouterr().out)
        operations = {
            item.action.name: item for item in endpoints(selected, web, "web")
        }

        async def submit(name: str, **fields: object) -> object:
            item = operations[name]
            assert item.model is not None
            return loads(await item.call(item.model.model_validate(fields)))

        assert await submit("get", id=book["id"]) == book
        assert await submit("update", id=book["id"], body={"title": "It"}) == {
            **book,
            "title": "It",
        }
        assert await submit("bulk_create", body=[{"title": "Solaris"}])
        assert await submit("bulk_delete", body=[book["id"]]) == {"count": 1}


async def test_rest_selection_does_not_limit_console() -> None:
    @all_in("console")
    @rest.datas(operations={"list"})
    class LibraryService(DataS[ShelfBookEntity]):
        config = DataS.options(operations=frozenset({"get", "list"}))

    class Library(Facade):
        library: LibraryService

    api = REST()
    api.include(Module(Library, configure=configure))
    async with TestREST(api.asgi(Boot(api))) as client:
        docs = (await client.get("/api/library/v0/openapi.json")).json()
        assert set(docs["paths"]) == {"/library"}
        assert set(docs["paths"]["/library"]) == {"get"}
    assert set(discover(actions(LibraryService()))) == {
        "/library list",
        "/library get",
    }


async def test_independent_datas_selections() -> None:
    @all_in
    @rest.datas(operations={"list"})
    @web.datas(operations={"get"})
    @grpc.datas(operations={"list", "get"})
    @cli.datas(operations={"create"})
    @mcp.datas(operations=set())
    @tui.datas(operations={"list"})
    class InventoryService(DataS[ShelfBookEntity]): ...

    service = InventoryService()
    selected = tuple(actions(service))
    assert {item.name for item in selected if includes(item, "cli", cli)} == {
        "create"
    }
    assert {item.action.name for item in endpoints(selected, web, "web")} == {
        "get"
    }
    assert {item.action.name for item in endpoints(selected, grpc, "grpc")} == {
        "get",
        "list",
    }
    assert await MCP().server(selected).list_tools() == []
    assert set(discover(selected)) == {"/inventory list"}
    assert "delete" in service.operations

    class Inventory(Facade):
        books: InventoryService

    terminal = TUI(View)
    terminal.include(Module(Inventory))
    async with Boot(terminal).action_scope(terminal) as scope:
        assert isinstance(scope, ViewActions)
        view = View()
        view.actions = scope
        books = view.get(Inventory).books
        table = next(components(books, view, {}, False))
        assert isinstance(table, Records) and table.operations == {"list"}
        with pytest.raises(FastSproutError, match="delete is disabled"):
            list(components(books.delete, view, {}, False))


def test_cli_selection_does_not_expose_tui() -> None:
    @cli.datas(operations={"get"})
    class InventoryService(DataS[ShelfBookEntity]): ...

    assert not discover(actions(InventoryService()))


def test_group_selections_and_explicit_override() -> None:
    @all_in.datas("network", operations={"list"}, exclude={"mcp"})
    @all_in.datas("console", operations={"create"})
    @rest.datas(operations={"get"})
    class InventoryService(DataS[ShelfBookEntity]): ...

    selected = tuple(actions(InventoryService()))
    assert {a.name for a in selected if includes(a, "rest", rest)} == {"get"}
    assert {a.name for a in selected if includes(a, "web", web)} == {"list"}
    assert {a.name for a in selected if includes(a, "cli", cli)} == {"create"}
    assert not any(includes(a, "mcp", mcp) for a in selected)
    assert set(discover(selected)) == {"/inventory create"}


def test_default_datas_groups() -> None:
    @all_in.datas(operations={"list"})
    class InventoryService(DataS[ShelfBookEntity]): ...

    selected = tuple(actions(InventoryService()))
    assert {a.name for a in selected if includes(a, "rest", rest)} == {"list"}
    assert set(discover(selected)) == {"/inventory list"}
    assert not any(includes(a, "events") for a in selected)
    with pytest.raises(FastSproutError, match="Duplicate DataS selections"):
        all_in.datas("console", operations={"get"})(InventoryService)
