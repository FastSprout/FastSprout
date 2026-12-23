"""Build a reusable query with field conditions, a lambda, and an async predicate.
The same query serves both list and count.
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


def hero_query(
    minimum_power: int, name_prefix: str
) -> sql.SQLQuery[HeroEntity]:
    return sql.SQLQuery(HeroEntity).where(
        HeroEntity.power.gte(minimum_power),
        lambda hero: hero.name.startswith(name_prefix),
    )


async def has_power(hero: HeroEntity) -> bool:
    return hero.power > 0


class HeroesService(DataS[HeroEntity]): ...


heroes = HeroesService()


async def main() -> None:
    async with database():
        async with DataR() as datar:
            for name, power in (
                ("Batman", 80),
                ("Batgirl", 100),
                ("Robin", 50),
            ):
                await heroes.create(
                    heroes.create_schema(name=name, power=power), datar=datar
                )

            query = hero_query(minimum_power=90, name_prefix="Bat").where(
                has_power
            )
            page = await heroes.list(query, datar=datar)
            count = await heroes.count(query, datar=datar)

            print("Selected heroes:", [hero.name for hero in page.items])
            print("Matching heroes:", count)


if __name__ == "__main__":
    asyncio.run(main())
