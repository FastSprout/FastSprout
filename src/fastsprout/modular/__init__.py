"""Typed public module facades."""

from .implementation import Facade, Module
from .protocols import Facadeable, Moduleable

__all__ = [
    "Facade",
    "Facadeable",
    "Module",
    "Moduleable",
]
