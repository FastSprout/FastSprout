"""Enable selected CRUD operations and change them on an existing service."""

import asyncio

from common import backend, database

from fastsprout.actions import DataS
from fastsprout.core import (
    UUID,
    Field,
    ReadField,
    uuid4,
)
from fastsprout.data import sql
from fastsprout.data.backend.sql import SQLField


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]


catalog = DataS(HeroEntity, operations=frozenset({"get", "list", "count"}))


async def main() -> None:
    async with database():
        try:
            await catalog.create(catalog.create_schema(name="Batman"))
        except AttributeError:
            print("Create disabled")

        catalog.operations = frozenset({"get", "list", "count", "create"})
        created = await catalog.create(catalog.create_schema(name="Batman"))
        print("Created:", created.name)


if __name__ == "__main__":
    asyncio.run(main())
