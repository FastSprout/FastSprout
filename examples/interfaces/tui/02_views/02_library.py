"""Edit books in a temporary SQLite database using Vim keys.

Save as library.py. Run `python -c "import library; library.run()"`.
Press a to add a title, i to edit it and dd to request deletion.
Closing the app discards the database.
"""

import asyncio

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import UUID, Field, ReadField
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.tui import TUI, ComposeResult, View
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.tui import BaseTestTUI


class BookEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str]


class BooksService(DataS[BookEntity]): ...


class LibraryFacade(Facade):
    books: BooksService


class Library(View):
    def compose(self) -> ComposeResult:
        yield LibraryFacade


library = Module(LibraryFacade)


async def main() -> None:
    terminal = TUI(Library, vim=True)
    terminal.include(library)
    async with TestSQLite(BookEntity):
        await Boot(terminal).run()


def run() -> None:
    asyncio.run(main())


class TestLibrary(BaseTestTUI[Library]):
    modules = (library,)
    vim = True

    async def test_add_book(self) -> None:
        async with TestSQLite(BookEntity), self.session() as (app, pilot):
            await pilot.press("a", "D", "u", "n", "e", "enter")
            assert app.view is not None
            print(
                "Created:",
                (await app.view.get(LibraryFacade).books.list()).items[0].title,
            )


if __name__ == "__main__":
    asyncio.run(TestLibrary().test_add_book())
