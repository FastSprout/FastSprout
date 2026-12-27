"""Render a list of typed results as one Rich table.

Replace `--output rich` with `--output json` to get an array.

Run: python 02_table.py --output rich report
"""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.modular import Module


class JobSchema(BaseSchema):
    job: str
    seconds: int


@cli
async def report() -> list[JobSchema]:
    """Show the slowest jobs first."""
    return [
        JobSchema(job="tests", seconds=48),
        JobSchema(job="build", seconds=17),
    ]


terminal = CLI()
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


if __name__ == "__main__":
    boot.launch()
