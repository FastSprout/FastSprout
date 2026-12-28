"""Read public documentation without activating a module."""

from typing import Protocol, runtime_checkable

__all__ = ["Helpable"]


@runtime_checkable
class Helpable(Protocol):
    def __help__(self) -> str: ...
