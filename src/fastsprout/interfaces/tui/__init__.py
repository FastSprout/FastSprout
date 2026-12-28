"""Declare interactive forms on FastSprout actions and services."""

from importlib import import_module
from sys import modules
from typing import TYPE_CHECKING

from ..common.terminal import TerminalBinding

tui: TerminalBinding = TerminalBinding()

__all__ = [
    "TUI",
    "ComposeResult",
    "DataTable",
    "Horizontal",
    "Image",
    "ImageSchema",
    "Input",
    "TUIApp",
    "Text",
    "Vertical",
    "View",
    "tui",
]

if TYPE_CHECKING:
    from .implementation import (
        TUI,
        ComposeResult,
        DataTable,
        Horizontal,
        Input,
        Text,
        TUIApp,
        Vertical,
        View,
    )
    from .implementation.images import Image, ImageSchema
else:

    def __getattr__(name: str) -> object:
        if name in __all__:
            target = (
                ".implementation.images"
                if name in {"Image", "ImageSchema"}
                else ".implementation"
            )
            # Passive declarations must work without the optional terminal toolkit.
            # pylint: disable-next=lazy-import
            return getattr(import_module(target, __name__), name)
        return object.__getattribute__(modules[__name__], name)
