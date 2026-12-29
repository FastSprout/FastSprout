"""Read business settings from the active module.

The operator supplies the quantity. The module supplies the unit price.

Run: python 02_settings.py pricing --quantity 3
"""

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, PositiveInt
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.modular import BaseSettings, Module


class PriceSettings(BaseSettings):
    unit_price: PositiveInt


class OrderSchema(BaseSchema):
    quantity: PositiveInt


class PriceSchema(BaseSchema):
    total: int


@cli
class PricingService:
    settings: PriceSettings = Depends()

    @action
    async def calculate(self, request: OrderSchema) -> PriceSchema:
        return PriceSchema(total=request.quantity * self.settings.unit_price)


terminal = CLI()
terminal.include(Module.from_namespace(__name__, PriceSettings(unit_price=12)))
boot = Boot(terminal)


if __name__ == "__main__":
    boot.launch()
