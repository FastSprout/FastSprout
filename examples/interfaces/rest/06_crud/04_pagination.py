"""Configure the page returned by a CRUD service."""

import asyncio

from fastsprout.actions import DataS, Page
from fastsprout.boot import Boot
from fastsprout.core import UUID, DependencyInjector, Field, ReadField
from fastsprout.data import DataR, provide_datar
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest


class BookEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str]


class BookPageSchema(Page[BookEntity]):
    source: str = "catalog"


@rest
class BooksService(DataS[BookEntity]):
    config = DataS.options(page=BookPageSchema)


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    async with TestSQLite(BookEntity), TestRest(api.asgi(Boot(api))) as client:
        path = "/api/04-pagination/v0/books"
        created = await client.post(path, json={"title": "Dune"})
        created.raise_for_status()
        response = await client.get(path)
        response.raise_for_status()
        page = response.json()
        print("Source:", page["source"])
        print("Books:", [book["title"] for book in page["items"]])


if __name__ == "__main__":
    asyncio.run(main())
