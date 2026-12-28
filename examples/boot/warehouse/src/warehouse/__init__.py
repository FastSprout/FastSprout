"""Check inventory from the command line or an interactive terminal."""

from typing import Literal

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.interfaces.common import Console
from fastsprout.interfaces.tui import TUI
from fastsprout.modular import Module

__all__ = ["boot"]


class StockRequestSchema(BaseSchema):
    item: Literal["pen", "notebook"]


class StockSchema(BaseSchema):
    available: int


@cli
async def stock(request: StockRequestSchema) -> StockSchema:
    """Show the number of items on hand."""
    return StockSchema(available=12 if request.item == "pen" else 4)


console = Console(CLI(), TUI())
console.include(Module.from_namespace(__name__))
boot = Boot(console)
