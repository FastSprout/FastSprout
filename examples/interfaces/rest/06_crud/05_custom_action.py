"""Add a custom action alongside the generated CRUD routes."""

import asyncio

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import (
    UUID,
    BaseSchema,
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


class BookCountSchema(BaseSchema):
    count: int


@rest
class BooksService(DataS[BookEntity]):
    @rest.query
    async def stats(self) -> BookCountSchema:
        return BookCountSchema(count=await self.count())


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    async with TestSQLite(BookEntity), TestRest(api.asgi(Boot(api))) as client:
        path = "/api/05-custom-action/v0/books"
        created = await client.post(path, json={"title": "Dune"})
        created.raise_for_status()
        response = await client.get(f"{path}/stats")
        response.raise_for_status()
        print("Books:", response.json()["count"])


if __name__ == "__main__":
    asyncio.run(main())
