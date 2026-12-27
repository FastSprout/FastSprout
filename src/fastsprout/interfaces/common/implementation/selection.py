"""Store the modules explicitly selected by one adapter."""

from collections.abc import Sequence

from fastsprout.core import FastSproutError

from ..protocols.helpable import Helpable
from ..protocols.moduleable import SelectedModule

__all__ = ["ModuleSelection", "TerminalSelection", "check_terminal"]


class ModuleSelection:
    """Optional module-selection implementation for structural adapters."""

    def __init__(self) -> None:
        self.selected: tuple[SelectedModule, ...] = ()

    @property
    def modules(self) -> Sequence[SelectedModule]:
        return self.selected

    def include(self, *modules: SelectedModule) -> None:
        self.selected += modules


class TerminalSelection(ModuleSelection):
    """Select modules for one interactive process."""

    uses_terminal: bool = True

    def __help__(self) -> str:
        """Read the selected public contracts without starting Boot."""
        return "\n\n".join(
            module.__help__()
            for module in self.modules
            if isinstance(module, Helpable)
        )


def check_terminal(adapters: Sequence[object]) -> None:
    if (
        sum(
            getattr(adapter, "uses_terminal", False) is True
            for adapter in adapters
        )
        > 1
    ):
        raise FastSproutError("Select only one terminal interface per Boot")
