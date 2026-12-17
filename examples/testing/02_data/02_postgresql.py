"""Run the same DataR operations against PostgreSQL in a disposable container.

Run this example with Docker using pytest -m integration.
TestPostgreSQL reuses the SQL context's table, session, and binding lifecycle.
Pass a configured PostgresContainer and engine/session factories for native
configuration; the default image is the public postgres image.
"""

from typing import AsyncIterator

from fastsprout.core import Field, ReadField
from fastsprout.data import DataR
from fastsprout.data.backend.sql import SQLEntity, SQLField, SQLSignpost
from fastsprout.testing.core import given, pytest, then, when
from fastsprout.testing.data import TestPostgreSQL, TestSQLDatabase


class HeroEntity(SQLEntity[int]):
    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str]


@given("an isolated PostgreSQL database for heroes")
async def database() -> AsyncIterator[TestSQLDatabase[SQLSignpost]]:
    async with TestPostgreSQL(HeroEntity) as database:
        yield database


@when("a hero is created and its transaction is committed")
async def created_hero(database: TestSQLDatabase[SQLSignpost]) -> HeroEntity:
    async with DataR() as datar:
        hero = await datar.ability(HeroEntity).create(
            HeroEntity(id=1, name="Batman")
        )
    return hero


@pytest.mark.integration
@then("the committed hero is visible in a new transaction")
async def test_get(created_hero: HeroEntity) -> None:
    async with DataR() as datar:
        hero = await datar.ability(HeroEntity).find_exactly_one(
            datar.ability(HeroEntity)
            .query_for()
            .where(HeroEntity.id.eq(created_hero.id))
        )
        assert hero.name == "Batman"
