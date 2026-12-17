"""Insert new entities or update existing ones using their identifiers.
Bulk upserts consume iterable inputs in chunks and return the configured read DTO.
"""

import asyncio

from common import backend, database

from fastsprout.actions import DataS
from fastsprout.core import UUID, Field, ReadDTO, ReadField, uuid4
from fastsprout.data import DataR, sql
from fastsprout.data.backend.sql import SQLField


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]
    power: Field[int]


class HeroRead(ReadDTO, HeroEntity): ...


heroes = DataS(HeroEntity, read=HeroRead, chunk_size=2)


async def main() -> None:
    async with database():
        async with DataR() as datar:
            created = await heroes.upsert(
                HeroEntity(name="Batman", power=80), datar=datar
            )
            print("Inserted:", created.name, created.power)
            updated = await heroes.upsert(
                HeroEntity(id=created.id, name="Batman", power=90), datar=datar
            )
            print("Updated:", updated.name, updated.power)
            inputs = (
                hero
                for hero in (
                    HeroEntity(name="Robin", power=50),
                    HeroEntity(id=created.id, name="Batman", power=100),
                    HeroEntity(name="Batgirl", power=70),
                )
            )
            async for hero in heroes.bulk_upsert(inputs, datar=datar):
                print(type(hero).__name__, hero.name, hero.power)
            print("Total:", await heroes.count(datar=datar))


if __name__ == "__main__":
    asyncio.run(main())
