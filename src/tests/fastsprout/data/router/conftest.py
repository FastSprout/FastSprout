from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine
from sqlmodel import Field as SQLField

from fastsprout.core import Field, ReadField
from fastsprout.data.backend.sql import SQLEntity, SQLSignpost
from fastsprout.data.backend.sql.helpers import TableName
from fastsprout.testing.core import given
from fastsprout.testing.data import TestSQLite


class ItemEntity(SQLEntity[int]):
    __tablename__ = TableName("item")

    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str] = Field(default="")


@given("an isolated SQLite database for DataR operations")
async def signpost() -> AsyncIterator[SQLSignpost]:
    async with TestSQLite(ItemEntity) as database:
        yield database.signpost


class JoinOrderEntity(SQLEntity[int]):
    id: ReadField[int] = SQLField(primary_key=True)
    customer_id: Field[int]
    product_id: Field[int]


class JoinCustomerEntity(SQLEntity[int]):
    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str]


class JoinProductEntity(SQLEntity[int]):
    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str]


@given("orders and their catalog stored in two isolated SQLite databases")
async def databases() -> AsyncIterator[tuple[AsyncEngine, AsyncEngine]]:
    async with (
        TestSQLite(JoinOrderEntity) as orders,
        TestSQLite(JoinCustomerEntity, JoinProductEntity) as catalog,
    ):
        async with orders.session() as session:
            session.add_all(
                [
                    JoinOrderEntity(id=1, customer_id=10, product_id=20),
                    JoinOrderEntity(id=2, customer_id=11, product_id=21),
                    JoinOrderEntity(id=3, customer_id=99, product_id=20),
                ]
            )
            await session.commit()
        async with catalog.session() as session:
            session.add_all(
                [
                    JoinCustomerEntity(id=10, name="Ada"),
                    JoinCustomerEntity(id=11, name="Lin"),
                    JoinProductEntity(id=20, name="Tea"),
                    JoinProductEntity(id=21, name="Coffee"),
                ]
            )
            await session.commit()
        yield orders.engine, catalog.engine
