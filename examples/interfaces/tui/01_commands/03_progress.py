"""Watch a stream and cancel a running action.

Run `python 03_progress.py` in a terminal. Enter `/countdown --seconds 10`, press Esc and start another countdown.

Run: python 03_progress.py countdown --seconds 2
"""

import asyncio
from typing import AsyncIterator

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, PositiveInt
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.interfaces.common import Console
from fastsprout.interfaces.tui import TUI, TUIApp
from fastsprout.modular import Module


class CountdownSchema(BaseSchema):
    seconds: PositiveInt


class TickSchema(BaseSchema):
    remaining: int


@cli
async def countdown(request: CountdownSchema) -> AsyncIterator[TickSchema]:
    """Count down to zero."""
    for remaining in range(request.seconds, 0, -1):
        yield TickSchema(remaining=remaining)
        await asyncio.sleep(1)
    yield TickSchema(remaining=0)


class ProgressApp(TUIApp):
    TITLE = "Countdown"

    def render_result(self, value: object) -> str:
        if isinstance(value, TickSchema):
            return f"{value.remaining} s" if value.remaining else "Done"
        return str(value)


terminal = Console(CLI(), TUI(app=ProgressApp))
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


if __name__ == "__main__":
    boot.launch()
