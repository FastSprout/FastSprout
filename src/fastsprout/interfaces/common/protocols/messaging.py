"""Subscriptions owned by one activation of an interface group."""

from contextlib import AbstractAsyncContextManager
from typing import Protocol, runtime_checkable

from fastsprout.core import DependencyInjector

from ..declaration import BoundAction
from .adapterable import ActionAdapterable
from .moduleable import SelectedModule

__all__ = ["Consumerable", "Subscriptionable"]


@runtime_checkable
class Subscriptionable(ActionAdapterable[SelectedModule], Protocol):
    def configure(self, injector: DependencyInjector) -> None: ...

    def subscribe(
        self, actions: tuple[BoundAction, ...]
    ) -> AbstractAsyncContextManager[None]: ...


class Consumerable(Protocol):
    def session(self) -> Subscriptionable: ...
