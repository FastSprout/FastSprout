"""Create and update related entities through the backend's ORM cascades.
The query explicitly loads relationships so they remain available after reading.
"""

import asyncio

from common import backend, database

from fastsprout.actions import DataS
from fastsprout.core import UUID, Field, ReadField, uuid4
from fastsprout.data import DataR, Relationship, sql
from fastsprout.data.backend.sql import SQLField, select, selectinload


class TeamEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]
    team: Field[TeamEntity] = Relationship()


heroes = DataS(HeroEntity)


async def main() -> None:
    async with database():
        async with DataR() as datar:
            created = await heroes.create(
                HeroEntity(
                    name="Batman", team=TeamEntity(name="Justice League")
                ),
                datar=datar,
            )
            query = sql.SQLQuery(
                HeroEntity,
                statement=select(HeroEntity)
                .where(HeroEntity.__table__.c.id == created.id)
                .options(selectinload("*")),
            )
            found = await heroes.find_exactly_one(query, datar=datar)
            found.team.name = "Justice League International"
            updated = await heroes.update(found, datar=datar)
            print(updated.name, "belongs to", updated.team.name)


if __name__ == "__main__":
    asyncio.run(main())
