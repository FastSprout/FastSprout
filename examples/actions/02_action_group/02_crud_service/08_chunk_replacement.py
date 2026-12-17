"""Replace each input chunk before the next dependency and backend write.
Returning Chunk replaces the batch; returning None keeps the current batch.
Only two inputs are read at a time, including for an async input generator.
"""

import asyncio
from typing import AsyncIterator

from common import backend, database

from fastsprout.actions import DataS
from fastsprout.core import UUID, Chunk, Depends, Field, ReadField, uuid4
from fastsprout.data import DataR, sql
from fastsprout.data.backend.sql import SQLField


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]


def named_heroes(entities: Chunk[HeroEntity]) -> Chunk[HeroEntity]:
    return Chunk(hero async for hero in entities if hero.name.strip())


def normalize(entities: Chunk[HeroEntity]) -> Chunk[HeroEntity]:
    async def normalized() -> AsyncIterator[HeroEntity]:
        names: list[str] = []
        async for hero in entities:
            hero.name = hero.name.strip()
            names.append(hero.name)
            yield hero
        print("Prepared chunk:", names)

    return Chunk(normalized())


heroes = DataS(
    HeroEntity,
    chunk_size=2,
    dependencies=[Depends(named_heroes), Depends(normalize)],
)


async def incoming() -> AsyncIterator[HeroEntity]:
    for name in (" Batman ", " ", "Robin"):
        yield heroes.create_schema(name=name)


async def main() -> None:
    async with database():
        async with DataR() as datar:
            async for hero in heroes.bulk_create(incoming(), datar=datar):
                print("Saved:", hero.name)


if __name__ == "__main__":
    asyncio.run(main())
