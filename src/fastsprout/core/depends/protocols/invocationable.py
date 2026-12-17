"""Contracts for dependency bindings and action-owned dependencies."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from inspect import BoundArguments, Parameter, Signature
from typing import Protocol, runtime_checkable
from uuid import UUID

from fastsprout.core.types.protocols.ables import Hashable

from ..marker import Dependency, DependsClass

__all__ = [
    "AsyncProviderCallable",
    "DependencyBindable",
    "DependencyOwnable",
    "MarkerReadable",
    "SyncProviderCallable",
]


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


class MarkerReadable(Protocol):
    def __call__(
        self, parameter: Parameter, annotation: object
    ) -> tuple[Dependency | None, object]: ...


class SyncProviderCallable(Protocol):
    def __call__(
        self,
        provider: Callable[..., object],
        bound: BoundArguments,
        *,
        cache: dict[object, object] | None = None,
        key: object = None,
    ) -> object: ...


class AsyncProviderCallable(Protocol):
    async def __call__(
        self,
        provider: Callable[..., object],
        bound: BoundArguments,
        *,
        cache: dict[object, object] | None = None,
        key: object = None,
    ) -> object: ...
