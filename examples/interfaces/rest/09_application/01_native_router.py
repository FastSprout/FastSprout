"""Add GET /items with FastAPI's APIRouter."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import APIRouter, Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest

router = APIRouter()


@router.get("/items")
async def items() -> list[str]:
    return ["Notebook", "Pen"]


class StockSchema(BaseSchema):
    quantity: int


@rest.query
async def stock() -> StockSchema:
    return StockSchema(quantity=12)


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    app = api.asgi(Boot(api))
    app.include_router(router)
    async with TestRest(app) as client:
        for path in ("/items", "/api/01-native-router/v0/stock"):
            response = await client.get(path)
            response.raise_for_status()
            print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
