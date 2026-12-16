"""Add FastAPI CORS middleware to the REST application."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import CORSMiddleware, Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class PriceSchema(BaseSchema):
    amount: int


@rest.query
async def price() -> PriceSchema:
    return PriceSchema(amount=12)


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    app = api.asgi(Boot(api))
    app.add_middleware(CORSMiddleware, allow_origins=["https://shop.example"])
    async with TestRest(app) as client:
        response = await client.get(
            "/api/02-cors/v0/price", headers={"Origin": "https://shop.example"}
        )
        response.raise_for_status()
        print(response.json())
        print(response.headers["access-control-allow-origin"])


if __name__ == "__main__":
    asyncio.run(main())
