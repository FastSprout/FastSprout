"""Continue a SQL query join with a stream join across two databases.

Customer and Order share a signpost: SQLQuery.join executes their join in
SQL. Country lives in another database, so it joins the resulting stream
through Python key functions. Both stages use one DataR context and start
reading only when iterated. The stream join indexes its right-hand source
in memory, then streams the left-hand rows.

SQLQuery infers the source type; source=sales_source pins its runtime instance.
It rejects Country in this SQL join because Country belongs to Geography;
joining its stream after the SQL stage remains allowed.
The typed bind calls also reject assigning a Geography entity to Sales.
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


class Sales(SQLSignpost): ...


class Geography(SQLSignpost): ...


class CustomerEntity(SQLEntity[int, Sales]):
    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str]
    country_id: Field[int]
    active: Field[bool] = Field(default=True)


class OrderEntity(SQLEntity[int, Sales]):
    id: ReadField[int] = SQLField(primary_key=True)
    customer_id: Field[int]


class CountryEntity(SQLEntity[int, Geography]):
    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str]


async def main() -> None:
    sales_engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    geography_engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with sales_engine.begin() as connection:
            for entity in (CustomerEntity, OrderEntity):
                await connection.run_sync(entity.__table__.create)
        async with geography_engine.begin() as connection:
            await connection.run_sync(CountryEntity.__table__.create)

        sales = async_sessionmaker(sales_engine, expire_on_commit=False)
        geography = async_sessionmaker(geography_engine, expire_on_commit=False)
        sales_source = Sales(sales)
        geography_source = Geography(geography)
        sales_source.bind(CustomerEntity)
        sales_source.bind(OrderEntity)
        geography_source.bind(CountryEntity)

        async with sales() as session:
            session.add_all(
                [
                    CustomerEntity(id=1, name="Ada", country_id=10),
                    CustomerEntity(id=2, name="Lin", country_id=20),
                    CustomerEntity(
                        id=3, name="Grace", country_id=10, active=False
                    ),
                    OrderEntity(id=100, customer_id=1),
                    OrderEntity(id=101, customer_id=2),
                    OrderEntity(id=102, customer_id=3),
                ]
            )
            await session.commit()
        async with geography() as session:
            session.add_all(
                [
                    CountryEntity(id=10, name="Poland"),
                    CountryEntity(id=20, name="Germany"),
                ]
            )
            await session.commit()

        customers = SQLQuery(CustomerEntity, source=sales_source).where(
            CustomerEntity.active.eq(True)
        )
        orders = customers.join(
            OrderEntity, CustomerEntity.id == OrderEntity.customer_id
        )
        orders.order_by(CustomerEntity.id)

        async with DataR() as datar:
            sales_rows = datar.stream(orders)
            countries = datar.stream(
                SQLQuery(CountryEntity, source=geography_source)
            )
            combined = sales_rows.join(
                countries,
                on=(lambda row: row[0].country_id, lambda country: country.id),
            )
            async for customer, order, country in combined:
                print(f"Order {order.id}: {customer.name}, {country.name}")
    finally:
        await geography_engine.dispose()
        await sales_engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
