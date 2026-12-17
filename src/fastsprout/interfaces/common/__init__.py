"""Common contracts, metadata and module selection for transports."""

from importlib import import_module
from sys import modules
from typing import TYPE_CHECKING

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
    "ModuleSelection",
    "ModuleSelectionable",
    "Operation",
    "bindings",
    "declare",
    "declare_action",
    "operation",
]


if TYPE_CHECKING:
    from .implementation.selection import ModuleSelection
else:

    def __getattr__(name: str) -> object:
        if name == "ModuleSelection":
            # Selection imports Modular, which already uses Common declarations.
            # pylint: disable-next=lazy-import
            return import_module(
                ".implementation.selection", __name__
            ).ModuleSelection
        return object.__getattribute__(modules[__name__], name)
