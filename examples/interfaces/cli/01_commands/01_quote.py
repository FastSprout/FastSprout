"""Calculate a quote with a validated quantity and a choice of currency."""

from typing import Literal

from fastsprout.boot import Boot
from fastsprout.boot.cli import launch
from fastsprout.core import BaseSchema, PositiveInt
from fastsprout.interfaces.cli import Cli, cli
from fastsprout.modular import Module


class QuoteRequestSchema(BaseSchema):
    item_count: PositiveInt
    currency: Literal["EUR", "PLN"] = "PLN"


class QuoteSchema(BaseSchema):
    total: int
    currency: str


@cli
async def quote(request: QuoteRequestSchema) -> QuoteSchema:
    """Quote the order in the selected currency."""
    price = 3 if request.currency == "EUR" else 12
    return QuoteSchema(
        total=price * request.item_count, currency=request.currency
    )


terminal = Cli()
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


def main() -> None:
    launch(boot)


if __name__ == "__main__":
    main()
