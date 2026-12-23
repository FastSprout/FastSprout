"""Public module capabilities independent of the facade implementation."""

from typing import Protocol

__all__ = ["Facadeable"]


class Facadeable(Protocol):
    @classmethod
    def __help__(cls) -> str: ...
