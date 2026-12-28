"""Declare Web bindings on FastSprout actions and services."""

from importlib import import_module
from sys import modules
from typing import TYPE_CHECKING

from ..common.decorator import ServiceBinding

web: ServiceBinding = ServiceBinding()

__all__ = ["Web", "web"]

if TYPE_CHECKING:
    from .implementation import Web
else:

    def __getattr__(name: str) -> object:
        if name == "Web":
            # Passive declarations must work without the optional Web SDK.
            # pylint: disable-next=lazy-import
            return import_module(".implementation", __name__).Web
        return object.__getattribute__(modules[__name__], name)
