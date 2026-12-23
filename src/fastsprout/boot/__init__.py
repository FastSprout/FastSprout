"""Compose adapters over a shared module lifetime."""

from typing import TYPE_CHECKING

from fastsprout.core.exceptions import FastSproutError

from .protocols import Adapterable, Bootable, Hostable

__all__ = ["Adapterable", "Boot", "Bootable", "Hostable"]


class BootAttributeError(FastSproutError, AttributeError):
    """Comply with Python's module attribute lookup protocol."""


if TYPE_CHECKING:
    from .implementation import Boot
else:

    def __getattr__(name: str) -> "type[Boot]":
        if name == "Boot":
            # The core Boot protocols remain available without boot extras.
            # pylint: disable-next=import-outside-toplevel,local-import
            from .implementation import Boot

            return Boot
        raise BootAttributeError(
            f"module {__name__!r} has no attribute {name!r}"
        )
