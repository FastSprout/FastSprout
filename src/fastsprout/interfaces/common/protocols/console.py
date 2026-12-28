"""Structural contracts for the two modes of a console."""

from collections.abc import Sequence
from typing import Protocol

from .adapterable import ActionAdapterable
from .moduleable import SelectedModule
from .viewable import ViewAdapterable

__all__ = ["CommandLineable", "Screenable"]


class CommandLineable(ActionAdapterable[SelectedModule], Protocol):
    @property
    def command_args(self) -> Sequence[str]: ...


class Screenable(ActionAdapterable[SelectedModule], ViewAdapterable, Protocol):
    """Interactive adapter with an optional view."""
