"""Expose selected CRUD operations while keeping DataS unchanged."""

import asyncio

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import UUID, Field, ReadField
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.common import all_in
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestREST


class BookEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str]


@all_in.datas("network", operations={"get"}, exclude={"mcp"})
@all_in.datas("console", operations={"get", "list", "create"})
@rest.datas(operations={"get", "list"})
class BooksService(DataS[BookEntity]): ...


async def main() -> None:
    api = REST()
    api.include(Module.from_namespace(__name__))
    async with TestSQLite(BookEntity), TestREST(api.asgi(Boot(api))) as client:
        books = "/api/10-selected-operations/v0/books"
        listed = await client.get(books)
        rejected = await client.post(books, json={"title": "Dune"})
        print("List:", listed.status_code)
        print("Create:", rejected.status_code)


if __name__ == "__main__":
    asyncio.run(main())
