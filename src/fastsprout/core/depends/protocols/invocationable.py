"""Contracts for dependency bindings and action-owned dependencies."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from inspect import BoundArguments, Signature
from typing import Protocol, runtime_checkable
from uuid import UUID

from fastsprout.core.types.protocols.ables import Hashable

from ..marker import DependsClass

__all__ = ["DependencyBindable", "DependencyOwnable"]


class DependencyBindable(Protocol):
    receiver: object | None
    cache_keys: set[Hashable]

    def bind(self, arguments: BoundArguments) -> None: ...

    def key[**P, R](
        self, signature: Signature, provider: Callable[P, R]
    ) -> UUID | None: ...


@runtime_checkable
class DependencyOwnable(Protocol):
    @property
    def dependencies(self) -> Sequence[DependsClass]: ...
