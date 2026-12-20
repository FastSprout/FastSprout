"""Create, read, update, and delete a book over HTTP using the testing-data extra."""

import asyncio

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import (
    UUID,
    DependencyInjector,
    Field,
    ReadField,
)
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
    author: Field[str]


@rest
class BooksService(DataS[BookEntity]): ...


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    async with TestSQLite(BookEntity), TestRest(api.asgi(Boot(api))) as client:
        books = "/api/01-crud/v0/books"
        created = await client.post(
            books, json={"title": "Dune", "author": "Frank Herbert"}
        )
        created.raise_for_status()
        collection = await client.get(books)
        collection.raise_for_status()
        assert collection.json()["items"] == [created.json()]
        path = f"{books}/{created.json()['id']}"

        found = await client.get(path)
        found.raise_for_status()
        updated = await client.put(path, json={"title": "Dune Messiah"})
        updated.raise_for_status()
        assert updated.json()["author"] == "Frank Herbert"
        deleted = await client.delete(path)
        deleted.raise_for_status()
        missing = await client.get(path)

        print("Created:", created.status_code)
        print("Read:", found.json()["title"])
        print("Updated:", updated.json()["title"])
        print("Deleted:", deleted.status_code)
        print("Read after delete:", missing.status_code)


if __name__ == "__main__":
    asyncio.run(main())
