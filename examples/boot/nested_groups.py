"""Call a nested service using its module's settings.

Run: python nested_groups.py
"""

import asyncio

from fastsprout.actions import action
from fastsprout.core import BaseSchema, Decimal, Depends, Field
from fastsprout.modular import BaseSettings, Facade, Module


class ShopSettings(BaseSettings):
    unit_price: Decimal


class QuantitySchema(BaseSchema):
    quantity: Field[int] = Field(gt=0)


class PriceSchema(BaseSchema):
    total: Decimal


@action
class PricesService:
    @action
    async def calculate(
        self, request: QuantitySchema, settings: ShopSettings = Depends()
    ) -> PriceSchema:
        return PriceSchema(total=settings.unit_price * request.quantity)


@action
class CatalogService:
    prices: PricesService = Depends()


class Shop(Facade):
    catalog: CatalogService


async def main() -> None:
    module = Module(Shop, ShopSettings(unit_price=Decimal("7.25")))
    async with module as shop:
        result = await shop.catalog.prices.calculate(QuantitySchema(quantity=3))
    assert result.total == Decimal("21.75")
    print(result.total)


if __name__ == "__main__":
    asyncio.run(main())
