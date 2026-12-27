"""Expose a command without request parameters.

Run: python 03_health.py health
"""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.modular import Module


class HealthSchema(BaseSchema):
    ready: bool


@cli
async def health() -> HealthSchema:
    """Check that the application started."""
    return HealthSchema(ready=True)


terminal = CLI()
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


if __name__ == "__main__":
    boot.launch()
