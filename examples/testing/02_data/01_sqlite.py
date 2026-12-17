"""Reuse an isolated SQLite database across committed DataR operations.

TestSQLite creates the selected tables and binds their signpost for the context.
It removes the tables and restores previous bindings on exit, including after
an exception. Pass an engine or a session factory for SQLAlchemy configuration.

Pytest runs database, created_hero, and test_get through fixture dependencies.
The database context stays open until the test finishes.
"""

from typing import AsyncIterator

from fastsprout.core import Field, ReadField
from fastsprout.data import DataR
from fastsprout.data.backend.sql import SQLEntity, SQLField, SQLSignpost
from fastsprout.testing.core import given, then, when
from fastsprout.testing.data import TestSQLDatabase, TestSQLite


class HeroEntity(SQLEntity[int]):
    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str]


@given("an isolated SQLite database for heroes")
async def database() -> AsyncIterator[TestSQLDatabase[SQLSignpost]]:
    async with TestSQLite(HeroEntity) as database:
        yield database


@when("a hero is created and its transaction is committed")
async def created_hero(database: TestSQLDatabase[SQLSignpost]) -> HeroEntity:
    async with DataR() as datar:
        hero = await datar.ability(HeroEntity).create(
            HeroEntity(id=1, name="Batman")
        )
    return hero


@then("the committed hero is visible in a new transaction")
async def test_get(created_hero: HeroEntity) -> None:
    async with DataR() as datar:
        hero = await datar.ability(HeroEntity).find_exactly_one(
            datar.ability(HeroEntity)
            .query_for()
            .where(HeroEntity.id.eq(created_hero.id))
        )
        assert hero.name == "Batman"
