"""Structural contracts for selecting modules and exposing actions."""

from collections.abc import Iterable
from contextlib import AbstractAsyncContextManager
from typing import Protocol, runtime_checkable

from ..declaration import BoundAction
from .selectionable import ModuleSelectionable

__all__ = ["ActionAdapterable", "ActionScopeable"]


@runtime_checkable
class ActionAdapterable[T](ModuleSelectionable[T], Protocol):
    async def run_actions(self, actions: Iterable[BoundAction], /) -> None: ...


class ActionScopeable[T](Protocol):
    def action_scope(
        self, adapter: ActionAdapterable[T], /
    ) -> AbstractAsyncContextManager[tuple[BoundAction, ...]]: ...
