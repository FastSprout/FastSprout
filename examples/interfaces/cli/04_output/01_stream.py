"""Emit one JSON object per batch.

Redirect the JSON Lines stream to a file or pipe it through `tee`.
See the [Bash pipeline](../../../../../guide/cli.md#pipe-results-between-commands) for both commands together.

Run: python 01_stream.py --output json batches --units 7
"""

from typing import AsyncIterator

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, PositiveInt
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.modular import Module


class ExportSchema(BaseSchema):
    units: PositiveInt


class BatchSchema(BaseSchema):
    start: int
    end: int


@cli
async def batches(request: ExportSchema) -> AsyncIterator[BatchSchema]:
    """Split an export into batches of three."""
    for start in range(1, request.units + 1, 3):
        yield BatchSchema(start=start, end=min(start + 2, request.units))


terminal = CLI()
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


if __name__ == "__main__":
    boot.launch()
