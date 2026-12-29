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
    from .groups import all_in
    from .implementation.network import Network
    from .implementation.selection import Console, Messaging, ModuleSelection
    from .implementation.server import NetworkSettings
else:

    def __getattr__(name: str) -> object:
        if name in {
            "all_in",
            "Console",
            "Messaging",
            "ModuleSelection",
            "Network",
            "NetworkSettings",
        }:
            component = {
                "all_in": ".groups",
                "Network": ".implementation.network",
                "NetworkSettings": ".implementation.server",
            }.get(name, ".implementation.selection")
            # Event and facade contracts need declarations without DataS or Boot.
            # pylint: disable-next=lazy-import
            return getattr(import_module(component, __name__), name)
        return object.__getattribute__(modules[__name__], name)
