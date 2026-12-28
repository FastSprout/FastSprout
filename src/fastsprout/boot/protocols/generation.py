"""Discover code generators without importing optional transport SDKs."""

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol, runtime_checkable

from fastsprout.interfaces.common import ActionAdapterable, BoundAction
from fastsprout.interfaces.common.protocols.moduleable import SelectedModule
from fastsprout.interfaces.common.protocols.network import Listenable

__all__ = ["GRPCExportable", "NetworkExportable"]


@runtime_checkable
class NetworkExportable(ActionAdapterable[SelectedModule], Protocol):
    @property
    def listeners(self) -> Mapping[int, Listenable]: ...


@runtime_checkable
class GRPCExportable(Protocol):
    def generate_grpc(
        self, actions: tuple[BoundAction, ...], output: Path, *, check: bool
    ) -> None: ...
