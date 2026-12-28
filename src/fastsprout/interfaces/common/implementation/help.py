"""Expose the selected public contract to Python's built-in help()."""

from ..protocols.helpable import Helpable

__all__ = ["HelpText"]


class HelpText(str):
    """Python reads __doc__ on instances without calling __help__."""

    def __get__(self, instance: Helpable | None, owner: type) -> str:
        return self if instance is None else instance.__help__()
