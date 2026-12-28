"""Collect several values by repeating one option.

Run: python 03_repeated_options.py total --quantity 2 --quantity 5
"""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.modular import Module


class BasketSchema(BaseSchema):
    quantity: list[int]


class TotalSchema(BaseSchema):
    units: int


@cli
async def total(request: BasketSchema) -> TotalSchema:
    """Add the quantities in a basket."""
    return TotalSchema(units=sum(request.quantity))


terminal = CLI()
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


if __name__ == "__main__":
    boot.launch()
