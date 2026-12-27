"""Browse stock commands and validate a replenishment request.

Run `fastsprout boot run --application warehouse:boot`
to open the interactive view. Use `python warehouse.py stock levels` for the
same service in the CLI.

Run: python warehouse.py stock forecast --quantity 3 --region South
"""

from typing import Literal

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, PositiveInt
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.interfaces.tui import TUI, TUIApp
from fastsprout.modular import Module


class DeliverySchema(BaseSchema):
    quantity: PositiveInt
    region: Literal["North", "South"] = "North"


class StockSchema(BaseSchema):
    region: str
    available: int


@cli
class StockService:
    @action
    async def levels(self) -> list[StockSchema]:
        """List inventory by region."""
        return [
            StockSchema(region="North", available=5),
            StockSchema(region="South", available=8),
        ]

    @action
    async def forecast(self, request: DeliverySchema) -> StockSchema:
        """Preview inventory after a delivery."""
        for row in await self.levels():
            if row.region == request.region:
                return StockSchema(
                    region=row.region,
                    available=row.available + request.quantity,
                )
        return StockSchema(region=request.region, available=request.quantity)


class StockApp(TUIApp):
    TITLE = "Warehouse"


terminal = TUI(app=StockApp)
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


if __name__ == "__main__":
    command = CLI()
    command.include(*terminal.modules)
    Boot(command).launch()
