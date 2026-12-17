"""Join entities selected by two queries.
Queries sharing a SQL signpost use a database join. Python predicates and
different signposts use the existing JoinedStream in the same DataR context.
"""

import asyncio

from common import backend, database

from fastsprout.actions import DataS
from fastsprout.core import UUID, Field, InternalField, ReadField, uuid4
from fastsprout.data import DataR, sql
from fastsprout.data.backend.sql import SQLField


class TeamEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]
    team_id: Field[UUID]
    secret: InternalField[str] = InternalField(default="hidden")


heroes = DataS(HeroEntity)
teams = DataS(TeamEntity)


async def main() -> None:
    async with database():
        async with DataR() as datar:
            team = await teams.create(
                TeamEntity(name="Justice League"), datar=datar
            )
            await heroes.create(
                HeroEntity(name="Batman", team_id=team.id), datar=datar
            )
            async for hero, team in heroes.join(
                sql.SQLQuery(HeroEntity),
                sql.SQLQuery(TeamEntity),
                on=(HeroEntity.team_id, TeamEntity.id),
                datar=datar,
            ):
                print(hero.name, "belongs to", team.name)


if __name__ == "__main__":
    asyncio.run(main())
