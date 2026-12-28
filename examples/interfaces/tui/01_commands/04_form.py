"""Fill a request form from a partial command.

Save as `booking.py`. Run `fastsprout boot run --application booking:boot`
and enter `/book --room studio`. Type a seat count and press Ctrl+R.
Use zero to see the validation error, then correct the count in place.
"""

import asyncio
from typing import Literal

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, PositiveInt
from fastsprout.interfaces.tui import TUI, tui
from fastsprout.modular import Module


class BookingSchema(BaseSchema):
    seats: PositiveInt
    room: Literal["hall", "studio"] = "hall"


class ReceiptSchema(BaseSchema):
    room: str
    total: int


@tui
async def book(request: BookingSchema) -> ReceiptSchema:
    """Reserve seats in the selected room."""
    rate = 8 if request.room == "studio" else 12
    return ReceiptSchema(room=request.room, total=rate * request.seats)


terminal = TUI()
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


async def main() -> None:
    async with boot.action_scope(terminal) as actions:
        app = terminal.build(actions)
        async with app.run_test() as pilot:
            app.prompt.value = "/book --room studio"
            await pilot.press("enter", "3", "ctrl+r")
            await pilot.pause()
            print(*(line.text for line in app.history.lines), sep="\n")


if __name__ == "__main__":
    asyncio.run(main())
