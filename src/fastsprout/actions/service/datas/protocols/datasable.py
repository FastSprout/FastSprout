"""Structural contract for data services and their schema-specific actions."""

from typing import Protocol, overload

from fastsprout.core import IdentificatorType, UndefinedType
from fastsprout.core.fields.field_assigment import FieldAssignment
from fastsprout.core.fields.field_predicate import FieldPredicate
from fastsprout.core.types import AnyIterable, LazyAwait
from fastsprout.data.capabilities.query import BaseQuery
from fastsprout.data.router import DataR
from fastsprout.data.streams.protocols import (
    AsyncCommonStreamable,
)

from .baseable import DataSBaseable
from .owners import (
    ConfiguredCreateOwnable,
    ConfiguredPatchOwnable,
    ConfiguredUpdateOwnable,
    CreateOwnable,
    EntityOwnable,
    PatchOwnable,
    QueryOwnable,
    UpdateOwnable,
)
from .typevars import (
    C,
    ConfiguredC,
    ConfiguredP,
    ConfiguredU,
    CreateSetting,
    E,
    P,
    R,
    U,
)

__all__ = ["DataSable"]


class DataSable(DataSBaseable[E, R, C, U, P, CreateSetting], Protocol):
    @overload
    async def create(
        self: ConfiguredCreateOwnable[E, R, ConfiguredC],
        entity: E | ConfiguredC,
        datar: DataR = ...,
    ) -> R: ...

    @overload
    async def create(
        self: "DataSable[E, R, C, U, P, UndefinedType]",
        entity: E | C,
        datar: DataR = ...,
    ) -> R: ...

    @overload
    async def update(
        self: UpdateOwnable[E, R, U], entity: E, /, *, datar: DataR = ...
    ) -> R: ...

    @overload
    async def update(
        self: ConfiguredUpdateOwnable[E, R, ConfiguredU],
        identifier: IdentificatorType,
        data: E | ConfiguredU,
        /,
        *,
        datar: DataR = ...,
        partial: bool = False,
    ) -> R: ...

    @overload
    async def update(
        self: UpdateOwnable[E, R, U],
        identifier: IdentificatorType,
        data: E | U,
        /,
        *,
        datar: DataR = ...,
        partial: bool = False,
    ) -> R: ...

    @overload
    async def patch(
        self: ConfiguredPatchOwnable[E, R, ConfiguredP],
        identifier: IdentificatorType,
        data: E | ConfiguredP,
        /,
        *,
        datar: DataR = ...,
    ) -> R: ...

    @overload
    async def patch(
        self: PatchOwnable[E, R, P],
        identifier: IdentificatorType,
        data: E | P,
        /,
        *,
        datar: DataR = ...,
    ) -> R: ...

    async def delete(
        self: EntityOwnable[E, R],
        identifier: IdentificatorType,
        datar: DataR = ...,
    ) -> int: ...

    async def upsert(
        self: EntityOwnable[E, R], entity: E, datar: DataR = ...
    ) -> R: ...

    @overload
    def bulk_create(
        self: ConfiguredCreateOwnable[E, R, ConfiguredC],
        entities: AnyIterable[E | ConfiguredC],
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

    @overload
    def bulk_update(
        self: ConfiguredUpdateOwnable[E, R, ConfiguredU],
        entities: AnyIterable[tuple[IdentificatorType, E | ConfiguredU]],
        /,
        *,
        datar: DataR = ...,
        partial: bool = False,
    ) -> AsyncCommonStreamable[R]: ...

    @overload
    def bulk_update(
        self: UpdateOwnable[E, R, U],
        entities: AnyIterable[E],
        /,
        *,
        datar: DataR = ...,
    ) -> AsyncCommonStreamable[R]: ...

    @overload
    def bulk_update(
        self: UpdateOwnable[E, R, U],
        entities: AnyIterable[tuple[IdentificatorType, E | U]],
        /,
        *,
        datar: DataR = ...,
        partial: bool = False,
    ) -> AsyncCommonStreamable[R]: ...

    @overload
    def bulk_patch(
        self: ConfiguredPatchOwnable[E, R, ConfiguredP],
        entities: AnyIterable[tuple[IdentificatorType, E | ConfiguredP]],
        /,
        *,
        datar: DataR = ...,
    ) -> AsyncCommonStreamable[R]: ...

    @overload
    def bulk_patch(
        self: PatchOwnable[E, R, P],
        entities: AnyIterable[tuple[IdentificatorType, E | P]],
        /,
        *,
        datar: DataR = ...,
    ) -> AsyncCommonStreamable[R]: ...

    def bulk_upsert(
        self: EntityOwnable[E, R],
        entities: AnyIterable[E],
        /,
        *,
        datar: DataR = ...,
    ) -> AsyncCommonStreamable[R]: ...

    def bulk_delete(
        self: EntityOwnable[E, R],
        identifiers: AnyIterable[IdentificatorType],
        /,
        *,
        datar: DataR = ...,
    ) -> LazyAwait[int]: ...

    @overload
    async def update_by_query[Statement, Value](
        self: QueryOwnable[E, R],
        query: BaseQuery[E, Statement],
        /,
        *assignments: FieldAssignment[Value],
        datar: DataR = ...,
    ) -> int: ...

    @overload
    async def update_by_query[Value](
        self: QueryOwnable[E, R],
        query: FieldPredicate[E],
        /,
        *assignments: FieldAssignment[Value] | FieldPredicate[E],
        datar: DataR = ...,
    ) -> int: ...

    @overload
    async def delete_by_query[Statement](
        self: QueryOwnable[E, R],
        query: BaseQuery[E, Statement],
        *,
        datar: DataR = ...,
    ) -> int: ...

    @overload
    async def delete_by_query(
        self: QueryOwnable[E, R],
        query: FieldPredicate[E],
        /,
        *predicates: FieldPredicate[E],
        datar: DataR = ...,
    ) -> int: ...
