"""Call a group created by a service property.

Run: python property_groups.py
"""

import asyncio

from fastsprout.actions import action
from fastsprout.core import BaseSchema, Decimal, Depends
from fastsprout.modular import BaseSettings, Facade, Module


class ShopSettings(BaseSettings):
    unit_price: Decimal


class PriceSchema(BaseSchema):
    amount: Decimal


@action
class PricesService:
    @action
    async def current(self, settings: ShopSettings = Depends()) -> PriceSchema:
        return PriceSchema(amount=settings.unit_price)


@action
class CatalogService:
    @property
    def prices(self) -> PricesService:
        return PricesService()


class Shop(Facade):
    catalog: CatalogService


async def main() -> None:
    async with Module(Shop, ShopSettings(unit_price=Decimal("7.25"))) as shop:
        prices = shop.catalog.prices
        price = await prices.current()
        assert price.amount == Decimal("7.25")
        print(price.amount)


if __name__ == "__main__":
    asyncio.run(main())
