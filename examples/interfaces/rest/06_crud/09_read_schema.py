"""Return a typed read DTO from a CRUD service."""

import asyncio

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import UUID, DependencyInjector, Field, ReadDTO, ReadField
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
    price: Field[int]


class BookRead(ReadDTO, BookEntity): ...


@rest
class BooksService(DataS[BookEntity, BookRead]):
    config = DataS.options(read_schema=BookRead)


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    async with TestSQLite(BookEntity), TestRest(api.asgi(Boot(api))) as client:
        books = "/api/09-read-schema/v0/books"
        created = await client.post(books, json={"title": "Dune", "price": 12})
        created.raise_for_status()
        response = await client.get(f"{books}/{created.json()['id']}")
        response.raise_for_status()
        print(response.json()["title"], response.json()["price"])
        async with DataR() as datar:
            book = await BooksService().get(
                UUID(created.json()["id"]), datar=datar
            )
        assert book is not None
        print(isinstance(book, BookRead))


if __name__ == "__main__":
    asyncio.run(main())
