"""Override entity defaults with write schemas and keep a precise custom read DTO type.
Create, update, and patch may use different BaseSchema contracts.
"""

import asyncio
from typing import assert_type

from common import backend, database

from fastsprout.actions import DataS, Page
from fastsprout.core import UUID, BaseSchema, Field, ReadDTO, ReadField, uuid4
from fastsprout.data import sql
from fastsprout.data.backend.sql import SQLField


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]
    power: Field[int] = Field(default=10)


class HeroRead(ReadDTO, HeroEntity):
    def label(self) -> str:
        return f"{self.name}: {self.power}"


class HeroCreateSchema(BaseSchema):
    name: Field[str]
    power: Field[int] = Field(default=20)


class HeroUpdateSchema(BaseSchema):
    name: Field[str]
    power: Field[int]


class HeroPatchSchema(BaseSchema):
    power: Field[int]


heroes = DataS(
    HeroEntity,
    read=HeroRead,
    create=HeroCreateSchema,
    update=HeroUpdateSchema,
    patch=HeroPatchSchema,
)


async def main() -> None:
    async with database():
        created = await heroes.create(HeroCreateSchema(name="Batman"))
        assert_type(created, HeroRead)
        print("Create:", created.label())

        patched = await heroes.patch(created.id, HeroPatchSchema(power=101))
        assert_type(patched, HeroRead)
        print("Patch:", patched.label())

        updated = await heroes.update(
            created.id, HeroUpdateSchema(name="Robin", power=50)
        )
        assert_type(updated, HeroRead)
        print("Update:", updated.label())

        page = await heroes.list()
        assert_type(page, Page[HeroRead])
        print("List:", [hero.label() for hero in page.items])


if __name__ == "__main__":
    asyncio.run(main())
