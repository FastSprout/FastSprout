"""Map read results into a custom response schema with an async function."""

import asyncio

from common import backend, database

from fastsprout.actions import DataS
from fastsprout.core import (
    UUID,
    BaseSchema,
    Field,
    InternalField,
    ReadField,
    uuid4,
)
from fastsprout.data import DataR, sql
from fastsprout.data.backend.sql import SQLField


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]
    secret: InternalField[str] = InternalField(default="hidden")


class HeroSummarySchema(BaseSchema):
    label: str


heroes = DataS(HeroEntity)


async def summarize(hero: HeroEntity) -> HeroSummarySchema:
    return HeroSummarySchema(label=hero.name.upper())


async def main() -> None:
    async with database():
        async with DataR() as datar:
            await heroes.create(HeroEntity(name="Batman"), datar=datar)
            async for summary in heroes.map(
                sql.SQLQuery(HeroEntity), summarize, datar=datar
            ):
                print(summary.model_dump_json())


if __name__ == "__main__":
    asyncio.run(main())
