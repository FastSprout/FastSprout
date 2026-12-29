"""Inspect the module selection without starting it."""

from fastsprout.interfaces.common.protocols.moduleable import (
    NamespaceModuleable,
)

from .discovery import ModuleGraph
from .runtime import Boot, selected_namespaces

__all__ = ["module_selection"]


def module_selection(
    boot: Boot,
) -> tuple[ModuleGraph, dict[str, NamespaceModuleable]]:
    selected = tuple(
        module
        for adapter in boot.adapters
        for module in (adapter.modules or boot.modules)
    )
    namespaces = selected_namespaces(selected)
    graph = ModuleGraph(
        tuple(
            module
            for module in selected
            if not isinstance(module, NamespaceModuleable)
        ),
        boot.internal,
    )
    return graph, namespaces
