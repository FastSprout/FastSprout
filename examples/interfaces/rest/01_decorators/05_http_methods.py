"""Declare individual PUT and DELETE routes."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class ItemSchema(BaseSchema):
    name: str


class ResultSchema(BaseSchema):
    removed: bool


@rest.put("/item")
async def replace(item: ItemSchema) -> ItemSchema:
    return item


@rest.delete("/item")
async def remove() -> ResultSchema:
    return ResultSchema(removed=True)


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.put(
            "/api/05-http-methods/v0/item", json={"name": "Notebook"}
        )
        response.raise_for_status()
        print(response.json())
        response = await client.delete("/api/05-http-methods/v0/item")
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
