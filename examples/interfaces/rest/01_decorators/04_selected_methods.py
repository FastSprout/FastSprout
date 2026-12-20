"""Expose selected service methods while keeping other actions local."""

import asyncio

from fastsprout.actions import Service, action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import BaseSettings, Module
from fastsprout.testing.interfaces import TestRest


class CatalogSettings(BaseSettings):
    price: int = 12


class PriceSchema(BaseSchema):
    amount: int


class PricesService(Service):
    @rest.query
    async def retail(
        self, settings: CatalogSettings = Depends()
    ) -> PriceSchema:
        return PriceSchema(amount=settings.price)

    @action
    async def internal(self) -> PriceSchema:
        return PriceSchema(amount=99)


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, CatalogSettings(price=24)))
    async with TestRest(api.asgi(Boot(api))) as client:
        base = "/api/04-selected-methods/v0/prices"
        retail = await client.get(f"{base}/retail")
        retail.raise_for_status()
        print(retail.json())
        print(
            "Internal endpoint:",
            (await client.get(f"{base}/internal")).status_code,
        )
    print("Internal action:", (await PricesService().internal()).amount)


if __name__ == "__main__":
    asyncio.run(main())
