"""Create a hero, finalize the write, and query it in the same DataR context."""

import asyncio

from fastsprout.core import UUID, Field, ReadField, uuid4
from fastsprout.data import DataR
from fastsprout.data.backend.sql import (
    SQLEntity,
    SQLField,
    SQLQuery,
    async_sessionmaker,
    create_async_engine,
    select,
)
from fastsprout.data.backend.sql.entity import SQL_ENTITY_REGISTRY, SQLSignpost

engine = create_async_engine("sqlite+aiosqlite:///:memory:")


sqlite_backend = SQLSignpost(async_sessionmaker(engine, expire_on_commit=False))

HERO_ID = uuid4()


class HeroEntity(SQLEntity[UUID]):
    __signpost__ = sqlite_backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]


FIND_HERO_WITH_ID = SQLQuery(
    entity=HeroEntity,
    statement=select(HeroEntity).where(HeroEntity.id.orm == HERO_ID),
)


async def main():
    async with engine.begin() as conn:
        await conn.run_sync(SQL_ENTITY_REGISTRY.metadata.create_all)

    async with DataR() as datar:
        hero_ability = datar.ability(HeroEntity)
        await hero_ability.create(HeroEntity(id=HERO_ID, name="Batman"))
        await datar.finalize()
        found = await hero_ability.find_exactly_one(FIND_HERO_WITH_ID)
        print(found.name, found.id == HERO_ID)


asyncio.run(main())
