"""Read one match, all matches, or a lazy stream through the same Query.
An explicit read DTO controls the fields returned by every read operation.
DataR binds the entity to its ability: `query_for()` and `query_for(Hero)`
create equivalent queries.
For exactly one match, pass a Query or field predicates combined with AND.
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


heroes = DataS(HeroEntity, read=HeroRead)


async def main() -> None:
    async with database():
        async with DataR() as datar:
            await heroes.bulk_create(
                (
                    HeroEntity(name=name, power=power)
                    for name, power in (("Batman", 80), ("Robin", 50))
                ),
                datar=datar,
            ).to_list()
            query = (
                datar.ability(HeroEntity).query_for().order_by(HeroEntity.power)
            )
            first = await heroes.find_first(query, datar=datar)
            print("First:", first.name if first else None)
            only = await heroes.find_exactly_one(
                HeroEntity.name.eq("Batman"),
                HeroEntity.power.gte(50),
                datar=datar,
            )
            print("Exactly one:", only.name)
            matches = await heroes.find_all(query, datar=datar)
            print("All:", [hero.name for hero in matches])
            async for hero in heroes.stream(query, datar=datar):
                print("Stream:", hero.name)


if __name__ == "__main__":
    asyncio.run(main())
