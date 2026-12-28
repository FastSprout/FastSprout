"""Declare MCP tools on FastSprout actions and services."""

from importlib import import_module
from sys import modules
from typing import TYPE_CHECKING

from ..common.decorator import ServiceBinding

mcp: ServiceBinding = ServiceBinding()

__all__ = ["MCP", "mcp"]

if TYPE_CHECKING:
    from .implementation import MCP
else:

    def __getattr__(name: str) -> object:
        if name == "MCP":
            # Passive declarations must work without the optional MCP SDK.
            # pylint: disable-next=lazy-import
            return import_module(".implementation", __name__).MCP
        return object.__getattribute__(modules[__name__], name)
