"""Contracts for declared DataS joins."""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from fastsprout.core.types import IdentificatorType
from fastsprout.data.entity import Entitieable
from fastsprout.data.router import DataR

__all__ = ["JoinFieldReadable", "Joinable"]


class JoinFieldReadable[E, Key](Protocol):
    @property
    def name(self) -> str: ...

    @property
    def entity_cls(self) -> type[E]: ...

    def __call__(self, entity: E, /) -> Key | None: ...


@runtime_checkable
class Joinable[E: Entitieable](Protocol):
    @property
    def name(self) -> str: ...

    @property
    def field(self) -> JoinFieldReadable[E, object]: ...

    @property
    def target(self) -> type[Entitieable[IdentificatorType, object]]: ...

    async def load(
        self, rows: Sequence[E], datar: DataR
    ) -> dict[IdentificatorType, Entitieable[IdentificatorType, object]]: ...
