"""Return the author when writing and reading books."""

import asyncio

from fastsprout.actions import DataS, Join
from fastsprout.boot import Boot
from fastsprout.core import (
    UUID,
    BaseSchema,
    DependencyInjector,
    Field,
    ReadField,
)
from fastsprout.data import DataR, Relationship, provide_datar
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest


class AuthorEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    name: Field[str]


class BookEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str]
    author: Field[AuthorEntity] = Relationship()
    author_id: Field[UUID | None] = Field(default=None)


class BookTitlePatchSchema(BaseSchema):
    title: str


@rest.datas(
    BookEntity,
    patch_schema=BookTitlePatchSchema,
)
class BooksService:
    config = DataS.options(
        joins=(Join(BookEntity.author_id, AuthorEntity, name="author"),)
    )


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    async with TestSQLite(AuthorEntity, BookEntity):
        async with DataR() as datar:
            author = await DataS(AuthorEntity).create(
                AuthorEntity(name="Frank Herbert"), datar=datar
            )
        async with TestRest(api.asgi(Boot(api))) as client:
            path = "/api/02-crud-join/v0/books"
            body = {"title": "Dune", "author_id": str(author.id)}
            created = await client.post(path, json=body)
            created.raise_for_status()
            item_path = f"{path}/{created.json()['id']}"
            replaced = await client.put(item_path, json=body)
            replaced.raise_for_status()
            patched = await client.patch(item_path, json={"title": "Dune"})
            patched.raise_for_status()
            listing = await client.get(path)
            listing.raise_for_status()
            response = await client.get(item_path)
            response.raise_for_status()
            item = response.json()
            assert item == created.json() == replaced.json() == patched.json()
            assert listing.json()["items"] == [item]
            print(item["title"], "by", item["author"]["name"])


if __name__ == "__main__":
    asyncio.run(main())
