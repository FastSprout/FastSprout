"""Configure explicit read and write DTOs without repeating entity fields.
DataS uses the entity for operations without a configured schema.
"""

import asyncio

from common import backend, database

from fastsprout.actions import DataS
from fastsprout.core import (
    UUID,
    Field,
    InternalField,
    ReadDTO,
    ReadField,
    WriteDTO,
    WriteField,
    uuid4,
)
from fastsprout.data import sql
from fastsprout.data.backend.sql import SQLField


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]
    power: Field[int] = Field(default=100)
    password: WriteField[str]
    audit_tag: InternalField[str] = InternalField(default="system")


class HeroCreate(WriteDTO, HeroEntity): ...


class HeroRead(ReadDTO, HeroEntity): ...


heroes = DataS(HeroEntity, create=HeroCreate, read=HeroRead)


async def main() -> None:
    async with database():
        payload = heroes.create_schema(name="Batman", password="secret")

        print("Create DTO fields:", sorted(vars(payload)))
        created = await heroes.create(payload)
        print("Created:", created.name, created.power)
        print("Read DTO fields:", sorted(vars(created)))


if __name__ == "__main__":
    asyncio.run(main())
