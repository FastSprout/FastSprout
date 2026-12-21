"""Create, update, patch, upsert, and delete books in batches."""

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


@rest
class BooksService(DataS[BookEntity]):
    config = DataS.options(chunk_size=2)


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    async with TestSQLite(BookEntity), TestRest(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/06-bulk-create/v0/books/bulk",
            json=[{"title": "Dune"}, {"title": "Foundation"}],
        )
        response.raise_for_status()
        print([book["title"] for book in response.json()])
        updated = await client.put(
            "/api/06-bulk-create/v0/books/bulk",
            json=[
                {"id": book["id"], "title": book["title"].upper()}
                for book in response.json()
            ],
        )
        updated.raise_for_status()
        print([book["title"] for book in updated.json()])
        patched = await client.patch(
            "/api/06-bulk-create/v0/books/bulk",
            json=[
                {"id": book["id"], "title": book["title"].title()}
                for book in updated.json()
            ],
        )
        patched.raise_for_status()
        print([book["title"] for book in patched.json()])
        upserted = await client.post(
            "/api/06-bulk-create/v0/books/bulk/upsert",
            json=[
                *[
                    {"id": book["id"], "title": book["title"]}
                    for book in patched.json()
                ],
                {"title": "Neuromancer"},
            ],
        )
        upserted.raise_for_status()
        print([book["title"] for book in upserted.json()])
        deleted = await client.request(
            "DELETE",
            "/api/06-bulk-create/v0/books/bulk",
            json=[book["id"] for book in upserted.json()],
        )
        deleted.raise_for_status()
        print(deleted.json())


if __name__ == "__main__":
    asyncio.run(main())
