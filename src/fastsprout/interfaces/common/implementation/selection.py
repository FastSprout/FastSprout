"""Store the modules explicitly selected by one adapter."""

from collections.abc import Sequence

from ..protocols.moduleable import SelectedModule

__all__ = ["ModuleSelection"]


class ModuleSelection:
    """Optional module-selection implementation for structural adapters."""

    def __init__(self) -> None:
        self.selected: tuple[SelectedModule, ...] = ()

    @property
    def modules(self) -> Sequence[SelectedModule]:
        return self.selected

    def include(self, *modules: SelectedModule) -> None:
        self.selected += modules
