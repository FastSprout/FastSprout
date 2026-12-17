"""Run DataR operations against Oracle Free with an asynchronous driver.

Run this example with Docker using pytest -m integration. TestOracle
starts an Oracle Free container, prepares the selected tables, and restores
entity bindings on exit. A configured OracleDbContainer selects credentials
and the service; engine and session factories retain native configuration.
Oracle VARCHAR2 columns require an explicit length, set here on the name field.
"""

from typing import AsyncIterator

from fastsprout.core import Field, ReadField
from fastsprout.data import DataR
from fastsprout.data.backend.sql import SQLEntity, SQLField, SQLSignpost
from fastsprout.testing.core import given, pytest, then, when
from fastsprout.testing.data import TestOracle, TestSQLDatabase


class HeroEntity(SQLEntity[int]):
    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str] = SQLField(max_length=100)


@given("an isolated Oracle database for heroes")
async def database() -> AsyncIterator[TestSQLDatabase[SQLSignpost]]:
    async with TestOracle(HeroEntity) as database:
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
