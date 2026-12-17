"""Read three entities with one SQL query and typed tuple results.

SQLQuery.join adds an INNER JOIN to the SQL statement. All participants
must share one SQLSignpost instance. Building the plan performs no reads;
DataR.stream opens the cursor when iteration starts. Use DataR.join for
entities from different sources.

The source type is declared once per entity. bind validates that declaration
before assigning the signpost. SQLQuery infers its source type from the entity,
so the IDE checks join targets without an explicit source argument.
Logical groups can combine fields from any entity already in the join.

Python predicates and iterator membership conditions run lazily on the
returned rows, before pagination. The join itself still runs in SQL.
"""

import asyncio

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

engine = create_async_engine("sqlite+aiosqlite:///:memory:")
factory = async_sessionmaker(engine, expire_on_commit=False)


class Sales(SQLSignpost): ...


backend = Sales(factory)


class CountryEntity(SQLEntity[int, Sales]):
    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str]


class CustomerEntity(SQLEntity[int, Sales]):
    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str]
    country_id: Field[int]


class OrderEntity(SQLEntity[int, Sales]):
    id: ReadField[int] = SQLField(primary_key=True)
    customer_id: Field[int]


backend.bind(CountryEntity)
backend.bind(CustomerEntity)
backend.bind(OrderEntity)


async def main() -> None:
    try:
        async with engine.begin() as connection:
            for entity in (CountryEntity, CustomerEntity, OrderEntity):
                await connection.run_sync(entity.__table__.create)
        async with factory() as session:
            session.add_all(
                [
                    CountryEntity(id=1, name="Poland"),
                    CountryEntity(id=2, name="Germany"),
                    CustomerEntity(id=10, name="Ada", country_id=2),
                    CustomerEntity(id=11, name="Lin", country_id=1),
                    CustomerEntity(id=12, name="Grace", country_id=2),
                    OrderEntity(id=99, customer_id=10),
                    OrderEntity(id=100, customer_id=10),
                    OrderEntity(id=101, customer_id=11),
                    OrderEntity(id=102, customer_id=12),
                ]
            )
            await session.commit()

        query = (
            SQLQuery(OrderEntity)
            .join(CustomerEntity, OrderEntity.customer_id == CustomerEntity.id)
            .join(CountryEntity, CustomerEntity.country_id == CountryEntity.id)
            .order_by(OrderEntity.id)
        )
        query.where(
            query.Or(
                CustomerEntity.name.eq("Ada"), CountryEntity.name.eq("Poland")
            ),
            OrderEntity.id.gte(100),
        )
        async with DataR() as datar:
            async for order, customer, country in datar.stream(query):
                print(f"Order {order.id}: {customer.name}, {country.name}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
