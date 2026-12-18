"""Expose module actions independently of its public facade."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


class CatalogSettings(BaseSettings):
    currency: str = "PLN"


class PriceSchema(BaseSchema):
    currency: str


@rest
class PricesService:
    @rest.query
    async def currency(
        self, settings: CatalogSettings = Depends()
    ) -> PriceSchema:
        return PriceSchema(currency=settings.currency)


@rest.get("/status")
async def status(settings: CatalogSettings = Depends()) -> PriceSchema:
    return PriceSchema(currency=settings.currency)


class CatalogFacade(Facade):
    prices: PricesService


catalog = Module(CatalogFacade, CatalogSettings(currency="EUR"))


async def main() -> None:
    api = Rest()
    api.include(catalog)
    async with TestRest(api.asgi(Boot(api))) as client:
        for path in ("/prices", "/status"):
            response = await client.get(f"/api/catalog/v0{path}")
            response.raise_for_status()
            print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
