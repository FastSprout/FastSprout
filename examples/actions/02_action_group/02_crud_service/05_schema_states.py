"""Use the entity, supply a custom schema, or disable an operation.
Undefined keeps defaults; a schema class overrides them; None disables CRUD.
"""

import asyncio

from common import backend, database

from fastsprout.actions import DataS
from fastsprout.core import (
    UUID,
    BaseSchema,
    Field,
    ReadField,
    Undefined,
    uuid4,
)
from fastsprout.data import sql
from fastsprout.data.backend.sql import SQLField


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]
    power: Field[int] = Field(default=100)


class HeroCreateSchema(BaseSchema):
    name: Field[str]
    power: Field[int] = Field(default=20)


default = DataS(HeroEntity, create=Undefined)
custom = DataS(HeroEntity, create=HeroCreateSchema)
catalog = DataS(HeroEntity, create=None, update=None, patch=None)


async def main() -> None:
    async with database():
        batman = await default.create(default.create_schema(name="Batman"))
        print("Entity schema:", batman.name, batman.power)

        robin = await custom.create(HeroCreateSchema(name="Robin"))
        print("Custom schema:", robin.name, robin.power)

        print("Create enabled:", "create" in catalog.operations)
        print("Catalog count:", await catalog.count())


if __name__ == "__main__":
    asyncio.run(main())
