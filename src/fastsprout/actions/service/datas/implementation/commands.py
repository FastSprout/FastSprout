from typing import overload

from typing_extensions import TypeVar

from fastsprout.core import Depends, IdentificatorType, Schema
from fastsprout.core.dto.conversion import project_read
from fastsprout.core.exceptions import FastSproutTypeError
from fastsprout.core.fields.visibility import EntityVisibility
from fastsprout.core.types import AnyIterable
from fastsprout.core.types.protocols.identificable import Identificatable
from fastsprout.data.entity import Entitieable
from fastsprout.data.router import DataR
from fastsprout.data.streams.protocols import AsyncCommonStreamable
from fastsprout.data.types import Valuable
from fastsprout.data.utils.iterable import achain

from ..protocols.owners import (
    ConfiguredCreateOwnable,
    ConfiguredPatchOwnable,
    ConfiguredUpdateOwnable,
    CreateOwnable,
    EntityOwnable,
    PatchOwnable,
    UpdateOwnable,
)
from .batches import batch_count, batch_stream
from .bulk_updates import bulk_patch, bulk_update, bulk_upsert
from .payloads import (
    find_entity,
    materialize,
    prepare_new_entity,
    prepare_upsert,
    prepare_write,
)
from .query_writes import delete_by_query, update_by_query

__all__ = [
    "bulk_create",
    "bulk_delete",
    "bulk_patch",
    "bulk_update",
    "bulk_upsert",
    "check_create_schema",
    "create",
    "create_entity",
    "delete",
    "delete_by_query",
    "patch",
    "update",
    "update_by_query",
    "upsert",
]

E = TypeVar("E", bound=Entitieable)
R = TypeVar("R", bound=Valuable | Entitieable, default=E)
C = TypeVar("C", bound=Schema | Entitieable, default=E)
U = TypeVar("U", bound=Schema | Entitieable, default=E)
P = TypeVar("P", bound=Schema | Entitieable, default=E)


@overload
async def create(
    self: ConfiguredCreateOwnable[E, R, C],
    entity: E | C,
    datar: DataR = Depends(),
) -> R: ...


@overload
async def create(
    self: CreateOwnable[E, R, C], entity: E | C, datar: DataR = Depends()
) -> R: ...


async def create(
    self: ConfiguredCreateOwnable[E, R, C] | CreateOwnable[E, R, C],
    entity: E | C,
    datar: DataR = Depends(),
) -> R:
    return await create_entity(self, self.create_schema, entity, datar)


async def create_entity(
    self: EntityOwnable[E, R],
    schema: type[object],
    entity: Schema | EntityVisibility,
    datar: DataR,
) -> R:
    schema = check_create_schema(schema)
    payload = await prepare_new_entity(self.entity, schema, entity, datar)
    created = await datar.ability(self.entity).create(payload)
    return project_read(created, self.read_schema)


def check_create_schema(
    schema: type[object],
) -> type[Schema | EntityVisibility]:
    if not isinstance(schema, type) or not issubclass(
        schema, (Schema, Entitieable)
    ):
        raise FastSproutTypeError(
            "create_schema must be a Schema or entity type"
        )
    return schema


@overload
async def update(
    self: UpdateOwnable[E, R, U], entity: E, /, *, datar: DataR = Depends()
) -> R: ...


@overload
async def update(
    self: ConfiguredUpdateOwnable[E, R, U],
    entity: IdentificatorType,
    data: E | U,
    /,
    *,
    datar: DataR = Depends(),
    partial: bool = False,
) -> R: ...


@overload
async def update(
    self: UpdateOwnable[E, R, U],
    entity: IdentificatorType,
    data: E | U,
    /,
    *,
    datar: DataR = Depends(),
    partial: bool = False,
) -> R: ...


async def update(
    self: ConfiguredUpdateOwnable[E, R, U] | UpdateOwnable[E, R, U],
    entity: E | IdentificatorType,
    data: E | U | None = None,
    /,
    *,
    datar: DataR = Depends(),
    partial: bool = False,
) -> R:
    if isinstance(entity, self.entity) and data is None:
        prepared = await materialize(self.entity, entity, datar, creating=False)
    elif data is not None and isinstance(entity, Identificatable):
        prepared = await prepare_write(
            self.entity,
            entity,
            data,
            self.update_schema,
            datar,
            partial=partial,
            merge_missing=partial,
        )
    else:
        raise FastSproutTypeError(
            "Use update(entity) or update(identifier, payload)"
        )
    updated = await datar.ability(self.entity).update(prepared)
    return project_read(updated, self.read_schema)


@overload
async def patch(
    self: ConfiguredPatchOwnable[E, R, P],
    identifier: IdentificatorType,
    data: E | P,
    /,
    *,
    datar: DataR = Depends(),
) -> R: ...


@overload
async def patch(
    self: PatchOwnable[E, R, P],
    identifier: IdentificatorType,
    data: E | P,
    /,
    *,
    datar: DataR = Depends(),
) -> R: ...


async def patch(
    self: ConfiguredPatchOwnable[E, R, P] | PatchOwnable[E, R, P],
    identifier: IdentificatorType,
    data: E | P,
    /,
    *,
    datar: DataR = Depends(),
) -> R:
    prepared = await prepare_write(
        self.entity,
        identifier,
        data,
        self.patch_schema,
        datar,
        partial=True,
    )
    updated = await datar.ability(self.entity).update(prepared)
    return project_read(updated, self.read_schema)


async def delete(
    self: EntityOwnable[E, R],
    identifier: IdentificatorType,
    datar: DataR = Depends(),
) -> int:
    found = await find_entity(self.entity, identifier, datar)
    if found is None:
        return 0
    return await datar.ability(self.entity).delete(found)


async def upsert(
    self: EntityOwnable[E, R], entity: E, datar: DataR = Depends()
) -> R:
    prepared = await prepare_upsert(self.entity, entity, datar)
    result = await datar.ability(self.entity).upsert(prepared)
    return project_read(result, self.read_schema)


@overload
def bulk_create(
    self: ConfiguredCreateOwnable[E, R, C],
    entities: AnyIterable[E | C],
    /,
    *,
    datar: DataR = Depends(),
) -> AsyncCommonStreamable[R]: ...


@overload
def bulk_create(
    self: CreateOwnable[E, R, C],
    entities: AnyIterable[E | C],
    /,
    *,
    datar: DataR = Depends(),
) -> AsyncCommonStreamable[R]: ...


@batch_stream
async def bulk_create(
    self: ConfiguredCreateOwnable[E, R, C] | CreateOwnable[E, R, C],
    entities: AnyIterable[E | C],
    /,
    *,
    datar: DataR = Depends(),
) -> list[R]:
    schema = check_create_schema(self.create_schema)
    relations: dict[int, EntityVisibility] = {}
    prepared: list[E] = [
        await prepare_new_entity(
            self.entity, schema, entity, datar, relations=relations
        )
        async for entity in achain(entities)
    ]
    created = await datar.ability(self.entity).bulk_create(prepared)
    return [project_read(entity, self.read_schema) for entity in created]


@batch_count
async def bulk_delete(
    self: EntityOwnable[E, R],
    identifiers: AnyIterable[IdentificatorType],
    /,
    *,
    datar: DataR = Depends(),
) -> int:
    entities: list[E] = []
    async for key in achain(identifiers):
        found = await find_entity(self.entity, key, datar)
        if found is not None:
            entities.append(found)
    return await datar.ability(self.entity).bulk_delete(entities)
