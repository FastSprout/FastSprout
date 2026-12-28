"""Preview a color palette in the command history.

Save as palette.py, run `fastsprout boot run --application palette:boot`
and enter `/palette`. The sample embeds a four-pixel PPM image so it
works without a file or network connection.
"""

import asyncio

from fastsprout.boot import Boot
from fastsprout.interfaces.tui import TUI, ImageSchema, tui
from fastsprout.modular import Module


@tui
async def palette() -> ImageSchema:
    return ImageSchema(
        data=b"P3\n4 1\n255\n15 23 42  13 148 136  250 204 21  244 63 94",
        alt="Midnight, teal, yellow and rose",
    )


terminal = TUI()
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


if __name__ == "__main__":
    print(asyncio.run(palette()).alt)
