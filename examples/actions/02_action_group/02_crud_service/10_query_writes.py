"""Update and delete a selection using Query conditions, ordering, and limits.
Both operations return the number of affected records.
"""

import asyncio

from common import backend, database

from fastsprout.actions import DataS
from fastsprout.core import UUID, Field, ReadField, uuid4
from fastsprout.data import DataR, sql
from fastsprout.data.backend.sql import SQLField


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]
    power: Field[int]


heroes = DataS(HeroEntity)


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
            query = datar.ability(HeroEntity).query_for(HeroEntity)
            selection = query.copy().where(HeroEntity.name.eq("Robin"))
            updated = await heroes.update_by_query(
                selection, HeroEntity.power.set(60), datar=datar
            )
            print("Updated:", updated)
            async for hero in heroes.stream(
                query.order_by(HeroEntity.power), datar=datar
            ):
                print(hero.name, hero.power)
            deleted = await heroes.delete_by_query(
                query.copy().limit(1), datar=datar
            )
            print("Deleted:", deleted)
            print("Remaining:", await heroes.count(datar=datar))


if __name__ == "__main__":
    asyncio.run(main())
