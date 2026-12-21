"""Validate CRUD updates with a dedicated schema."""

import asyncio

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import (
    UUID,
    BaseSchema,
    DependencyInjector,
    Field,
    PositiveInt,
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
    price: Field[int]


class BookUpdateSchema(BaseSchema):
    title: str
    price: PositiveInt


@rest
class BooksService(DataS[BookEntity]):
    config = DataS.options(update_schema=BookUpdateSchema)


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    async with TestSQLite(BookEntity), TestRest(api.asgi(Boot(api))) as client:
        books = "/api/08-update-schema/v0/books"
        created = await client.post(books, json={"title": "Dune", "price": 12})
        created.raise_for_status()
        book_id = created.json()["id"]
        updated = await client.put(f"{books}/{book_id}", json={"price": 15})
        invalid = await client.put(f"{books}/{book_id}", json={"price": 0})
        bulk = await client.put(
            f"{books}/bulk", json=[{"id": book_id, "price": 20}]
        )
        updated.raise_for_status()
        bulk.raise_for_status()
        print(updated.json()["title"], updated.json()["price"])
        print("Invalid price:", invalid.status_code)
        print([book["price"] for book in bulk.json()])


if __name__ == "__main__":
    asyncio.run(main())
