"""Expose one action with an explicit HTTP method and status."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class ItemSchema(BaseSchema):
    name: str


@rest.post("/items", status_code="HTTP_201_CREATED")
async def create(item: ItemSchema) -> ItemSchema:
    return item


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/01-action/v0/items", json={"name": "Notebook"}
        )
        response.raise_for_status()
        print(response.status_code, response.json())


if __name__ == "__main__":
    asyncio.run(main())
