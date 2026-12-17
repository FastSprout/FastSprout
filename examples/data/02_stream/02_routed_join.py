"""Join entities from two separate databases through their signposts."""

import asyncio
from typing import AsyncIterator, assert_type

from fastsprout.core import Field, ReadField, asynccontextmanager
from fastsprout.data import DataR
from fastsprout.data.backend.sql import (
    SQLEntity,
    SQLField,
    SQLQuery,
    async_sessionmaker,
    create_async_engine,
    select,
)
from fastsprout.data.backend.sql.entity import SQLSignpost


class OrderEntity(SQLEntity[int]):
    id: ReadField[int] = SQLField(primary_key=True)
    customer_id: Field[int]


class CustomerEntity(SQLEntity[int]):
    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str]


@asynccontextmanager
async def database[E: SQLEntity[int]](
    entity: type[E], rows: list[E]
) -> AsyncIterator[None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(entity.__table__.create)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        entity.__signpost__ = SQLSignpost(factory)
        async with factory() as session:
            session.add_all(rows)
            await session.commit()
        yield
    finally:
        await engine.dispose()


async def main() -> None:
    async with (
        database(
            OrderEntity,
            [
                OrderEntity(id=1, customer_id=10),
                OrderEntity(id=2, customer_id=11),
            ],
        ),
        database(
            CustomerEntity,
            [
                CustomerEntity(id=10, name="Ada"),
                CustomerEntity(id=11, name="Lin"),
            ],
        ),
        DataR() as data,
    ):
        # Join accepts the same queries as DataR.stream.
        orders = data.join(SQLQuery(entity=OrderEntity))  # (1)!
        everyone = orders.join(
            SQLQuery(entity=CustomerEntity),
            on=(
                lambda row: row[0].customer_id,  # (2)!
                lambda customer: customer.id,
            ),
        )
        # A query can restrict one source before the in-memory join.
        only_ada = orders.join(
            SQLQuery(
                entity=CustomerEntity,
                statement=select(CustomerEntity).where(
                    CustomerEntity.name.orm == "Ada"  # (3)!
                ),
            ),
            on=(lambda row: row[0].customer_id, lambda customer: customer.id),
        )

        rows = await only_ada.to_list()
        assert_type(rows, list[tuple[OrderEntity, CustomerEntity]])
        print([(order.id, customer.name) for order, customer in rows])

        # Branching does not change the earlier plan. Consume within DataR.
        result = [
            (order.id, customer.name) async for order, customer in everyone
        ]
        print(result)


if __name__ == "__main__":
    asyncio.run(main())
