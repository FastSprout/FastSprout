"""Group commands under a service and complete enum values.

Run: python 02_service.py stock by-region
"""

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, StrEnum
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.modular import Module


class Region(StrEnum):
    NORTH = "north"
    SOUTH = "south"


class RegionSchema(BaseSchema):
    region: Region


class StockSchema(BaseSchema):
    available: int


class RegionalStockSchema(BaseSchema):
    region: Region
    available: int


@cli
class StockService:
    @action
    async def count(self, request: RegionSchema) -> StockSchema:
        """Count products in one region."""
        return StockSchema(available=5 if request.region == Region.NORTH else 8)

    @action
    async def by_region(self) -> list[RegionalStockSchema]:
        """Show the stock for every region."""
        rows = []
        for region in Region:
            stock = await self.count(RegionSchema(region=region))
            rows.append(
                RegionalStockSchema(region=region, available=stock.available)
            )
        return rows

    @action
    async def total(self) -> StockSchema:
        """Count products across all regions."""
        return StockSchema(
            available=sum(row.available for row in await self.by_region())
        )


terminal = CLI()
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


if __name__ == "__main__":
    boot.launch()
