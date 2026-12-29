"""HTTP applications and native listeners sharing one worker."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from ..declaration import BoundAction
from .adapterable import ActionScopeable, InterfaceGroupable
from .moduleable import SelectedModule

if TYPE_CHECKING:
    from starlette.applications import Starlette

__all__ = ["HTTPMountable", "Listenable", "WorkerGroupable"]


@runtime_checkable
class HTTPMountable(Protocol):
    """Build an ASGI application with routes relative to its prefix."""

    @property
    def prefix(self) -> str: ...

    def build_asgi(self, actions: tuple[BoundAction, ...], /) -> Starlette: ...


@runtime_checkable
class Listenable(Protocol):
    """Keep a native server listening until its worker shuts down."""

    @property
    def port(self) -> int: ...

    def listen(
        self, actions: tuple[BoundAction, ...], /
    ) -> AbstractAsyncContextManager[object]: ...


@runtime_checkable
class WorkerGroupable(InterfaceGroupable[SelectedModule], Protocol):
    """Expose one worker application and check its configured listeners."""

    @property
    def requires_workers(self) -> bool: ...

    def start_workers(
        self,
        factory: str,
        environment: Callable[[], dict[str, str]],
        *,
        shared: bool,
    ) -> None: ...

    def asgi(self, boot: ActionScopeable[SelectedModule]) -> Starlette: ...
