"""Validate a path parameter with FastAPI's Path marker."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Path, Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class ItemRequestSchema(BaseSchema):
    item_id: Annotated[int, Path(alias="id", gt=0)]


class ItemSchema(BaseSchema):
    name: str


@rest.get("/items/{id}")
async def item(request: Annotated[ItemRequestSchema, Depends()]) -> ItemSchema:
    return ItemSchema(name=f"Item {request.item_id}")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/09-path-marker/v0/items/5")
        response.raise_for_status()
        print(response.json())
        invalid = await client.get("/api/09-path-marker/v0/items/0")
        assert invalid.status_code == 422
        print(invalid.status_code)


if __name__ == "__main__":
    asyncio.run(main())
