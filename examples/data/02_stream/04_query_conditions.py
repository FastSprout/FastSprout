"""Build field conditions once and reuse them in Query and stream.filter.

Query exposes And, Or, Xor, and Nand. Field methods check their value types.
Hero declares CRM as its source type; SQLQuery preserves the Hero type.
An iterator passed to in_ is read on first evaluation and cached for reuse;
it must be finite, and its values occupy memory until the condition is freed.
"""

import asyncio
from typing import AsyncIterator

from fastsprout.core import Field, ReadField
from fastsprout.data import DataR
from fastsprout.data.backend.sql import (
    SQLEntity,
    SQLField,
    SQLQuery,
    SQLSignpost,
    async_sessionmaker,
    create_async_engine,
)


class CRM(SQLSignpost): ...


engine = create_async_engine("sqlite+aiosqlite:///:memory:")
factory = async_sessionmaker(engine, expire_on_commit=False)
backend = CRM(factory)


class HeroEntity(SQLEntity[int, CRM]):
    __signpost__ = backend

    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str]
    power: Field[int]
    active: Field[bool]


async def selected_powers() -> AsyncIterator[int]:
    yield 10
    yield 20


async def main() -> None:
    try:
        async with engine.begin() as connection:
            await connection.run_sync(HeroEntity.__table__.create)
        async with factory() as session:
            session.add_all(
                [
                    HeroEntity(id=1, name="Batman", power=80, active=True),
                    HeroEntity(id=2, name="Robin", power=20, active=False),
                    HeroEntity(id=3, name="Batgirl", power=60, active=True),
                ]
            )
            await session.commit()

        selected = HeroEntity.power.in_(selected_powers())
        query = SQLQuery(HeroEntity)
        query.where(
            query.Or(
                HeroEntity.name.eq("Batman"),
                HeroEntity.power.gte(50),
                selected,
                HeroEntity.power.between(50, 50),
            ),
            lambda hero: hero.active,
        ).order_by(HeroEntity.id)

        async with DataR() as data:
            found = await data.stream(query).to_list()
            reused = (
                await data.stream(SQLQuery(HeroEntity))
                .filter(selected)
                .to_list()
            )
            exclusive = await data.stream(
                SQLQuery(HeroEntity).where(
                    query.Xor(
                        HeroEntity.name.eq("Batman"), HeroEntity.power.gte(50)
                    )
                )
            ).to_list()
            print("Query:", [hero.name for hero in found])
            print("Reused condition:", [hero.name for hero in reused])
            print("Exclusive condition:", [hero.name for hero in exclusive])
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
