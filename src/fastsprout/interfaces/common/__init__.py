"""Shared contracts and metadata for interfaces."""

from .declaration import (
    ActionGroup,
    Binding,
    BoundAction,
    Operation,
    bindings,
    declare,
    declare_action,
    operation,
)
from .protocols import ActionAdapterable, ActionScopeable, ModuleSelectionable

__all__ = [
    "ActionAdapterable",
    "ActionGroup",
    "ActionScopeable",
    "Binding",
    "BoundAction",
    "ModuleSelectionable",
    "Operation",
    "bindings",
    "declare",
    "declare_action",
    "operation",
]
