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
from .groups import all_in
from .protocols import (
    ActionAdapterable,
    ActionScopeable,
    InterfaceGroupable,
    ModuleSelectionable,
)
from .types import InterfaceGroup, InterfaceName

__all__ = [
    "ActionAdapterable",
    "ActionGroup",
    "ActionScopeable",
    "Binding",
    "BoundAction",
    "Console",
    "InterfaceGroup",
    "InterfaceGroupable",
    "InterfaceName",
    "Messaging",
    "ModuleSelection",
    "ModuleSelectionable",
    "Network",
    "NetworkSettings",
    "Operation",
    "all_in",
    "bindings",
    "declare",
    "declare_action",
    "operation",
]


if TYPE_CHECKING:
    from .implementation.network import Network
    from .implementation.selection import Console, Messaging, ModuleSelection
    from .implementation.server import NetworkSettings
else:

    def __getattr__(name: str) -> object:
        if name in {
            "Console",
            "Messaging",
            "ModuleSelection",
            "Network",
            "NetworkSettings",
        }:
            component = {"Network": "network", "NetworkSettings": "server"}.get(
                name, "selection"
            )
            # Selection imports Modular, which already uses Common declarations.
            # pylint: disable-next=lazy-import
            selection = import_module(f".implementation.{component}", __name__)
            return getattr(selection, name)
        return object.__getattribute__(modules[__name__], name)
