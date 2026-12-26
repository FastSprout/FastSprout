"""Declare terminal commands on FastSprout actions and services."""

from importlib import import_module
from sys import modules
from typing import TYPE_CHECKING

from .declaration import cli

__all__ = ["Cli", "cli"]

if TYPE_CHECKING:
    from .implementation import Cli
else:

    def __getattr__(name: str) -> object:
        if name == "Cli":
            # Passive declarations must work without the optional Typer SDK.
            # pylint: disable-next=lazy-import
            return import_module(".implementation", __name__).Cli
        return object.__getattribute__(modules[__name__], name)
