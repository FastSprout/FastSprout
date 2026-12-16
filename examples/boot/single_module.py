"""Run a native action through a facade with explicit module settings.

Run: uv run --extra modular python examples/boot/single_module.py
"""

import asyncio
from decimal import Decimal

from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import Depends
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    unit_price: Decimal


@action
class PricesService:
    async def calculate(
        self, quantity: int, settings: Settings = Depends()
    ) -> Decimal:
        """Calculate the price for a positive quantity."""
        if quantity <= 0:
            raise ValueError("Quantity must be positive")
        return settings.unit_price * quantity


class Pricing(Facade):
    prices: PricesService


async def main() -> None:
    module = Module(Pricing, Settings(unit_price=Decimal("7.25")))
    async with module as pricing:
        result = await pricing.prices.calculate(quantity=3)
    assert result == Decimal("21.75")
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
