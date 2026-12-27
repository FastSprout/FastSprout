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
from .protocols import (
    ActionAdapterable,
    ActionScopeable,
    InterfaceGroupable,
    ModuleSelectionable,
)

__all__ = [
    "ActionAdapterable",
    "ActionGroup",
    "ActionScopeable",
    "Binding",
    "BoundAction",
    "Console",
    "InterfaceGroupable",
    "ModuleSelection",
    "ModuleSelectionable",
    "Operation",
    "bindings",
    "declare",
    "declare_action",
    "operation",
]


if TYPE_CHECKING:
    from .implementation.selection import Console, ModuleSelection
else:

    def __getattr__(name: str) -> object:
        if name in {"Console", "ModuleSelection"}:
            # Selection imports Modular, which already uses Common declarations.
            # pylint: disable-next=lazy-import
            selection = import_module(".implementation.selection", __name__)
            return getattr(selection, name)
        return object.__getattribute__(modules[__name__], name)
