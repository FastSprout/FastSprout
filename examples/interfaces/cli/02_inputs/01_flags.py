"""Turn a boolean default off with a negative flag.

Omit `--no-notify` to keep notifications enabled. Try `--help` after `plan` to see both flag names.

Run: python 01_flags.py plan --no-notify
"""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.modular import Module


class PlanSchema(BaseSchema):
    notify: bool = True


class StepsSchema(BaseSchema):
    steps: list[str]


@cli
async def plan(request: PlanSchema) -> StepsSchema:
    """Preview the release steps."""
    steps = ["build", "test"]
    if request.notify:
        steps.append("notify")
    return StepsSchema(steps=steps)


terminal = CLI()
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


if __name__ == "__main__":
    boot.launch()
