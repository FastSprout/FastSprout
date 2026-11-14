"""Contracts for adapter composition and shared module lifetimes."""

from .protocols import Adapterable, Bootable, Hostable

__all__ = ["Adapterable", "Bootable", "Hostable"]
