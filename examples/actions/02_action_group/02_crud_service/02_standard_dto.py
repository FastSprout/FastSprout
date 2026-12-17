"""Read a hero through a custom HeroRead DTO with its own label method."""

import asyncio
from typing import assert_type

from common import backend, database

from fastsprout.actions import DataS
from fastsprout.core import UUID, Field, ReadDTO, ReadField, uuid4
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


class HeroRead(ReadDTO, HeroEntity):
    def label(self) -> str:
        return f"{self.name}: {self.power}"


heroes = DataS(
    HeroEntity,
    read=HeroRead,
)


async def main() -> None:
    async with database():
        created = await heroes.create(
            HeroEntity(
                name="Batman",
                power=100,
            )
        )

        found = await heroes.get(created.id)
        assert_type(found, HeroRead | None)

        assert found is not None
        print(found.label())


if __name__ == "__main__":
    asyncio.run(main())
