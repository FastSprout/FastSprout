"""Run a native action through a facade with explicit module settings.

Run: uv run --extra modular python examples/boot/single_module.py
"""

import asyncio

from fastsprout.actions import action
from fastsprout.core import BaseSchema, Decimal, Depends, Field
from fastsprout.modular import BaseSettings, Facade, Module


class Settings(BaseSettings):
    unit_price: Decimal


class QuantitySchema(BaseSchema):
    quantity: Field[int] = Field(gt=0)


class PriceSchema(BaseSchema):
    total: Decimal


@action
class PricesService:
    @action
    async def calculate(
        self, request: QuantitySchema, settings: Settings = Depends()
    ) -> PriceSchema:
        return PriceSchema(total=settings.unit_price * request.quantity)


class Pricing(Facade):
    prices: PricesService


async def main() -> None:
    module = Module(Pricing, Settings(unit_price=Decimal("7.25")))
    async with module as pricing:
        result = await pricing.prices.calculate(QuantitySchema(quantity=3))
    assert result.total == Decimal("21.75")
    print(result.total)


if __name__ == "__main__":
    asyncio.run(main())
