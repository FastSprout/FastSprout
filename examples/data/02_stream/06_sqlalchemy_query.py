"""Combine a SQLAlchemy aggregate query with SQLQuery conditions and paging.

Find active customers with at least two paid orders totaling 100 or more.
SQLAlchemy builds a CTE with GROUP BY and HAVING, then joins it to customers.
Use field.orm for SQLAlchemy expressions; field.eq builds our query predicate.

SQLQuery accepts the finished Select through statement=. It still selects
Customer entities, so DataR.stream yields typed Customers rather than raw rows.
The CTE, join, extra condition, ordering and limit all execute in SQL.
"""

import asyncio

from fastsprout.core import Field, ReadField
from fastsprout.data import DataR, sql
from fastsprout.data.backend.sql import (
    SQLEntity,
    SQLField,
    SQLQuery,
    SQLSignpost,
    async_sessionmaker,
    create_async_engine,
    select,
)

engine = create_async_engine("sqlite+aiosqlite:///:memory:")
factory = async_sessionmaker(engine, expire_on_commit=False)
backend = SQLSignpost(factory)


class CustomerEntity(SQLEntity[int]):
    __signpost__ = backend

    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str]
    active: Field[bool] = Field(default=True)


class OrderEntity(SQLEntity[int]):
    __signpost__ = backend

    id: ReadField[int] = SQLField(primary_key=True)
    customer_id: Field[int]
    amount: Field[int]
    paid: Field[bool] = Field(default=True)


async def main() -> None:
    try:
        async with engine.begin() as connection:
            for entity in (CustomerEntity, OrderEntity):
                await connection.run_sync(entity.__table__.create)
        async with factory() as session:
            session.add_all(
                [
                    CustomerEntity(id=1, name="Ada"),
                    CustomerEntity(id=2, name="Grace"),
                    CustomerEntity(id=3, name="Linus", active=False),
                    CustomerEntity(id=4, name="Margaret"),
                    OrderEntity(id=1, customer_id=1, amount=80),
                    OrderEntity(id=2, customer_id=1, amount=70),
                    OrderEntity(id=3, customer_id=2, amount=200),
                    OrderEntity(id=4, customer_id=2, amount=100, paid=False),
                    OrderEntity(id=5, customer_id=3, amount=150),
                    OrderEntity(id=6, customer_id=3, amount=150),
                    OrderEntity(id=7, customer_id=4, amount=60),
                    OrderEntity(id=8, customer_id=4, amount=60),
                ]
            )
            await session.commit()

        paid_orders = (
            select(
                OrderEntity.customer_id.orm.label("customer_id"),
                sql.sum(OrderEntity.amount.orm).label("total"),
            )
            .where(OrderEntity.paid.orm.is_(True))
            .group_by(OrderEntity.customer_id.orm)
            .having(sql.count() >= 2, sql.sum(OrderEntity.amount.orm) >= 100)
            .cte("paid_orders")
        )
        statement = (
            select(CustomerEntity)
            .join(
                paid_orders, CustomerEntity.id.orm == paid_orders.c.customer_id
            )
            .order_by(paid_orders.c.total.desc(), CustomerEntity.id.orm)
        )
        query = (
            SQLQuery(CustomerEntity, statement=statement)
            .where(CustomerEntity.active.eq(True))
            .limit(1)
        )

        print("Top active customer by paid order total:")
        async with DataR() as datar:
            async for customer in datar.stream(query):
                print(f"{customer.id}: {customer.name}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
