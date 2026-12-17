"""Use a service hierarchy to derive a nested REST route."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, Field
from fastsprout.interfaces.rest import Query, Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class ItemQuerySchema(BaseSchema):
    item_id: Field[int] = Field(alias="item-id")


class OrderQuerySchema(BaseSchema):
    order_id: int
    limit: int = 1


class LookupResultSchema(BaseSchema):
    description: str


class OrderCountSchema(BaseSchema):
    count: int


@rest
class ItemModelService:
    @rest.query
    async def lookup_item(
        self, query: Annotated[ItemQuerySchema, Query()]
    ) -> LookupResultSchema:
        return LookupResultSchema(description=f"Item {query.item_id}")


@rest
class OrdersService:
    items: ItemModelService = Depends()

    @rest.get("/orders/{order_id}/lookup")
    async def lookup(
        self, query: Annotated[OrderQuerySchema, Depends()]
    ) -> LookupResultSchema:
        return LookupResultSchema(
            description=f"Order {query.order_id}, limit {query.limit}"
        )

    @rest.query
    async def count(self) -> OrderCountSchema:
        return OrderCountSchema(count=2)


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    app = api.asgi(Boot(api))
    async with TestRest(app) as client:
        for path in (
            "/api/01-nested-routes/v0/orders/42/lookup?limit=2",
            "/api/01-nested-routes/v0/orders/item-model/lookup-item?item-id=3",
        ):
            response = await client.get(path)
            response.raise_for_status()
            print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
