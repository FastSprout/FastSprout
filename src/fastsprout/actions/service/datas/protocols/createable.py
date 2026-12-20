"""Typed create operations for data services."""

from typing import Protocol, overload

from typing_extensions import TypeVar

from fastsprout.core import Schema, UndefinedType
from fastsprout.core.types import AnyIterable
from fastsprout.data.entity import Entitieable
from fastsprout.data.router import DataR
from fastsprout.data.streams.protocols import AsyncCommonStreamable
from fastsprout.data.types import Valuable

from .owners import ConfiguredCreateOwnable, CreateOwnable

__all__ = ["Createable"]

E = TypeVar("E", bound=Entitieable, contravariant=True)
R = TypeVar("R", bound=Valuable | Entitieable, default=E)
C = TypeVar("C", bound=Schema | Entitieable, default=E, contravariant=True)
Configured = TypeVar("Configured", bound=Schema | Entitieable)
Setting = TypeVar(
    "Setting", bound=UndefinedType | None, default=UndefinedType, covariant=True
)


class Createable(Protocol[E, R, C, Setting]):
    @overload
    async def create(
        self: ConfiguredCreateOwnable[E, R, Configured],
        entity: E | Configured,
        datar: DataR = ...,
    ) -> R: ...

    @overload
    async def create(
        self: "Createable[E, R, C, UndefinedType]",
        entity: E | C,
        datar: DataR = ...,
    ) -> R: ...

    @overload
    def bulk_create(
        self: ConfiguredCreateOwnable[E, R, Configured],
        entities: AnyIterable[E | Configured],
        /,
        *,
        datar: DataR = ...,
    ) -> AsyncCommonStreamable[R]: ...

    @overload
    def bulk_create(
        self: CreateOwnable[E, R, C],
        entities: AnyIterable[E | C],
        /,
        *,
        datar: DataR = ...,
    ) -> AsyncCommonStreamable[R]: ...
