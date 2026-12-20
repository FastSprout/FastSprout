"""Expose selected CRUD operations while keeping DataS unchanged."""

import asyncio

from fastsprout.actions import DataS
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


@rest(operations={"get", "list"})
class BooksService(DataS[BookEntity]): ...


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    async with TestSQLite(BookEntity), TestRest(api.asgi(Boot(api))) as client:
        books = "/api/10-selected-operations/v0/books"
        listed = await client.get(books)
        rejected = await client.post(books, json={"title": "Dune"})
        print("List:", listed.status_code)
        print("Create:", rejected.status_code)


if __name__ == "__main__":
    asyncio.run(main())
