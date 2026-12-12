"""Store the modules explicitly selected by one adapter."""

from collections.abc import Sequence

from pydantic_settings import BaseSettings

from ..protocols.facadeable import Facadeable
from ..protocols.moduleable import Moduleable

__all__ = ["ModuleSelection"]


class ModuleSelection:
    """Optional module-selection implementation for structural adapters."""

    def __init__(self) -> None:
        self.selected: tuple[Moduleable[Facadeable, BaseSettings], ...] = ()

    @property
    def modules(self) -> Sequence[Moduleable[Facadeable, BaseSettings]]:
        return self.selected

    def include(self, *modules: Moduleable[Facadeable, BaseSettings]) -> None:
        self.selected += modules
