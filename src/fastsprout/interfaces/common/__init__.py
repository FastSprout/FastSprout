"""Shared contracts and metadata for interfaces."""

from .declaration import (
    Binding,
    Operation,
    bindings,
    declare,
    declare_action,
    operation,
)
from .protocols import ModuleSelectionable

__all__ = [
    "Binding",
    "ModuleSelectionable",
    "Operation",
    "bindings",
    "declare",
    "declare_action",
    "operation",
]
