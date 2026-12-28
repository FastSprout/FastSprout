"""Describe each interface's explicit module selection."""

from fastsprout.interfaces.common.protocols.moduleable import (
    NamespaceModuleable,
    SelectedModule,
)

from .discovery import ModuleGraph
from .runtime import Boot

__all__ = ["interface_documentation"]


def module_name(module: SelectedModule, graph: ModuleGraph) -> str:
    if isinstance(module, NamespaceModuleable):
        return module.namespace
    facade = module.facade
    return graph.owner(facade) or f"{facade.__module__}.{facade.__qualname__}"


def interface_documentation(boot: Boot, graph: ModuleGraph) -> str:
    """List selected modules without starting adapters or their dependencies."""
    if not boot.adapters:
        return ""
    lines = ["## Selected interfaces\n"]
    for adapter in boot.adapters:
        names = ", ".join(
            f"`{module_name(m, graph)}`"
            for m in (adapter.modules or boot.modules)
        )
        lines.append(f"- `{type(adapter).__name__}`: {names or 'no modules'}")
    return "\n".join(lines) + "\n"
