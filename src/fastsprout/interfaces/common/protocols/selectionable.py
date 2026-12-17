"""Select declarations without activating them."""

from collections.abc import Sequence
from typing import Protocol

__all__ = ["ModuleSelectionable"]


class ModuleSelectionable[T](Protocol):
    @property
    def modules(self) -> Sequence[T]: ...

    def include(self, *modules: T) -> None: ...
