"""Declare interactive forms on FastSprout actions and services."""

from importlib import import_module
from sys import modules
from typing import TYPE_CHECKING

from ..common.terminal import TerminalBinding

tui: TerminalBinding = TerminalBinding()

__all__ = [
    "TUI",
    "ComposeResult",
    "Horizontal",
    "TUIApp",
    "Vertical",
    "View",
    "tui",
]

if TYPE_CHECKING:
    from .implementation import (
        TUI,
        ComposeResult,
        Horizontal,
        TUIApp,
        Vertical,
        View,
    )
else:

    def __getattr__(name: str) -> object:
        if name in __all__:
            # Passive declarations must work without the optional terminal toolkit.
            # pylint: disable-next=lazy-import
            return getattr(import_module(".implementation", __name__), name)
        return object.__getattribute__(modules[__name__], name)
