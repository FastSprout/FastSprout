"""Read and query capabilities exposed by data services."""

import builtins
from collections.abc import AsyncGenerator, Hashable, Sequence
from typing import Annotated, Protocol, overload

from annotated_types import Ge

from fastsprout.core import BaseSchema, IdentificatorType, Schema
from fastsprout.core.depends import DependsClass
from fastsprout.core.fields.field_predicate import FieldPredicate
from fastsprout.core.fields.field_ref import FieldRef
from fastsprout.data.capabilities.query import BaseQuery
from fastsprout.data.entity import Entitieable
from fastsprout.data.router import DataR
from fastsprout.data.streams.protocols import AsyncCommonStreamable
from fastsprout.data.types import MapperCallable

from ..types import DataSOperation, Page
from .owners import PageOwnable, QueryOwnable
from .typevars import C, CreateSetting, E, P, R, U

__all__ = ["DataSBaseable"]


class DataSBaseable(Protocol[E, R, C, U, P, CreateSetting]):
    entity: type[E]
    read_schema: type[R]
    page_schema: type[Page[R]]
    filter_schema: type[BaseSchema] | None
    create_schema: type[C]
    update_schema: type[U]
    patch_schema: type[P]
    operations: frozenset[DataSOperation]
    dependencies: Sequence[DependsClass]
    chunk_size: Annotated[int, Ge(1)]

    def apply_filters(
        self: QueryOwnable[E, R], filters: BaseSchema
    ) -> tuple[FieldPredicate[E], ...]: ...

    async def get[Statement](
        self: QueryOwnable[E, R],
        identifier: IdentificatorType | BaseQuery[E, Statement],
        datar: DataR = ...,
    ) -> R | None: ...

    async def exists[Statement](
        self: QueryOwnable[E, R],
        identifier: IdentificatorType | BaseQuery[E, Statement],
        datar: DataR = ...,
    ) -> bool: ...

    async def count[Statement](
        self: QueryOwnable[E, R],
        query: BaseQuery[E, Statement] | None = ...,
        *,
        datar: DataR = ...,
    ) -> int: ...

    async def list[Statement](
        self: PageOwnable[E, R],
        query: BaseQuery[E, Statement] | None = ...,
        *,
        filters: BaseSchema | None = ...,
        datar: DataR = ...,
    ) -> Page[R]: ...

    async def find_first[Statement](
        self: QueryOwnable[E, R],
        query: BaseQuery[E, Statement],
        *,
        datar: DataR = ...,
    ) -> R | None: ...

    async def find_exactly_one[Statement](
        self: QueryOwnable[E, R],
        query: BaseQuery[E, Statement] | FieldPredicate[E],
        *predicates: FieldPredicate[E],
        datar: DataR = ...,
    ) -> R: ...

    async def find_all[Statement](
        self: QueryOwnable[E, R],
        query: BaseQuery[E, Statement],
        *,
        datar: DataR = ...,
    ) -> builtins.list[R]: ...

    @overload
    def stream[Statement](
        self: QueryOwnable[E, R],
        query: BaseQuery[E, Statement],
        *,
        datar: DataR = ...,
    ) -> AsyncCommonStreamable[R]: ...

    @overload
    def stream(
        self: QueryOwnable[E, R],
        query: FieldPredicate[E],
        /,
        *predicates: FieldPredicate[E],
        datar: DataR = ...,
    ) -> AsyncCommonStreamable[R]: ...

    def map[O: Schema, Statement](
        self: QueryOwnable[E, R],
        query: BaseQuery[E, Statement],
        mapper: MapperCallable[R, O],
        *,
        datar: DataR = ...,
    ) -> AsyncGenerator[O, None]: ...

    def join[Other: Entitieable, Left, Right, Key: Hashable, LeftOrm, RightOrm](
        self: QueryOwnable[E, R],
        query: BaseQuery[E, Left],
        other: BaseQuery[Other, Right],
        *,
        on: tuple[FieldRef[E, Key, LeftOrm], FieldRef[Other, Key, RightOrm]],
        datar: DataR = ...,
    ) -> AsyncGenerator[tuple[R, Other], None]: ...
