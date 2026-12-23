"""Create a nested service with a typed dependency factory.

The factory's return type lets FastSprout discover the nested routes.
"""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class ItemSchema(BaseSchema):
    name: str


@rest
class ItemsService:
    @rest.query
    async def read(self) -> ItemSchema:
        return ItemSchema(name="Notebook")


def provide_items() -> ItemsService:
    return ItemsService()


@rest
class OrdersService:
    items: ItemsService = Depends(provide_items)


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/08-service-factory/v0/orders/items/read"
        )
        response.raise_for_status()
        assert response.json() == {"name": "Notebook"}
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
