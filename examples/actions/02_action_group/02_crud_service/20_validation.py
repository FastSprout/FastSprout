"""Compose @action dependencies for validation, normalization, and delete protection.
Configure DataS with .dependency or Depends(action).
"""

import asyncio

from common import backend, database

from fastsprout.actions import DataS, WriteOperation, action
from fastsprout.core import UUID, Depends, Field, ReadField, uuid4
from fastsprout.data import DataR, sql
from fastsprout.data.backend.sql import SQLField


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]
    power: Field[int] = Field(default=100)


async def check_power(entity: HeroEntity) -> None:
    if entity.power < 0:
        raise ValueError("Power must be non-negative")


@action(dependencies=[Depends(check_power)])
async def normalize_hero(entity: HeroEntity) -> None:
    entity.name = entity.name.strip()


async def protect_delete(operation: WriteOperation) -> None:
    if operation == "delete":
        raise PermissionError("Deleting heroes is forbidden")


heroes = DataS(HeroEntity, dependencies=[Depends(protect_delete)])
creator = DataS(HeroEntity, dependencies=[normalize_hero.dependency])


async def main() -> None:
    async with database():
        async with DataR() as datar:
            created = await creator.create(
                creator.create_schema(name="  Batman  "), datar=datar
            )
            print("Created:", created.name, created.power)
            try:
                await creator.create(
                    creator.create_schema(name="Robin", power=-1), datar=datar
                )
            except ValueError as error:
                print("Rejected:", error)
            try:
                await heroes.delete(created.id, datar=datar)
            except PermissionError as error:
                print("Rejected:", error)


if __name__ == "__main__":
    asyncio.run(main())
