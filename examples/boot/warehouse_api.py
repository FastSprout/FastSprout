"""Check inventory once and keep serving the stock level over HTTP."""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.interfaces.common import Console, Network
from fastsprout.interfaces.rest import REST, rest
from fastsprout.interfaces.tui import TUI
from fastsprout.modular import BaseSettings, Module


class WarehouseSettings(BaseSettings):
    warehouse_region: str = "eu"


class StockSchema(BaseSchema):
    region: str
    available: int


def prepare() -> None:
    print(f"Preparing warehouse in {WarehouseSettings().warehouse_region}")


@rest.query
@cli
async def stock(settings: WarehouseSettings = Depends()) -> StockSchema:
    """Show the current inventory."""
    return StockSchema(region=settings.warehouse_region, available=12)


boot = Boot(
    Console(CLI(), TUI()),
    Network(REST(), before_start=prepare),
    modules=(Module.from_namespace(__name__, WarehouseSettings),),
)
