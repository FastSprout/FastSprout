"""Create, update, and delete a hero with DataS."""

import asyncio
from typing import assert_type

from common import backend, database

from fastsprout.actions import DataS
from fastsprout.core import UUID, Field, ReadField, uuid4
from fastsprout.data import sql
from fastsprout.data.backend.sql import SQLField


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(
        default_factory=uuid4,
        primary_key=True,
    )
    name: Field[str]
    power: Field[int]


heroes = DataS(HeroEntity)


async def main() -> None:
    async with database():
        created = await heroes.create(
            HeroEntity(
                name="Batman",
                power=100,
            )
        )
        assert_type(created, HeroEntity)

        found = await heroes.get(created.id)
        assert_type(found, HeroEntity | None)

        assert found is not None

        updated = await heroes.update(
            found.model_copy(
                update={"power": 101},
            )
        )
        assert_type(updated, HeroEntity)

        await heroes.delete(updated.id)

        print(found.name, updated.power, "deleted")


if __name__ == "__main__":
    asyncio.run(main())
