"""Structural contracts for console transports."""

from collections.abc import Iterable, Sequence
from typing import Protocol, runtime_checkable

from ..declaration import BoundAction
from .adapterable import ActionAdapterable
from .moduleable import SelectedModule
from .selectionable import ModuleSelectionable
from .viewable import ViewAdapterable

__all__ = ["CommandLineable", "Screenable", "Stdioable"]


class CommandLineable(ActionAdapterable[SelectedModule], Protocol):
    @property
    def command_args(self) -> Sequence[str]: ...


class Screenable(ActionAdapterable[SelectedModule], ViewAdapterable, Protocol):
    """Interactive adapter with an optional view."""


@runtime_checkable
class Stdioable(ModuleSelectionable[SelectedModule], Protocol):
    async def run_stdio(self, actions: Iterable[BoundAction], /) -> None: ...
