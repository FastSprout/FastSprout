"""Adapter composition and active-host contracts."""

from .adapterable import Adapterable
from .bootable import Bootable
from .compositionable import CompositionHostable
from .hostable import Hostable

__all__ = [
    "Adapterable",
    "Bootable",
    "CompositionHostable",
    "Hostable",
]
