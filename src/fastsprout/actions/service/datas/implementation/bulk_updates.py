"""Update, patch, and upsert entities in bounded batches."""

from collections.abc import Iterable, Sequence
from typing import overload

from typing_extensions import TypeVar

from fastsprout.core import Depends, IdentificatorType, Schema
from fastsprout.core.dto.conversion import project_read
from fastsprout.core.types import AnyIterable
from fastsprout.data.entity import Entitieable
from fastsprout.data.router import DataR
from fastsprout.data.streams.protocols import AsyncCommonStreamable
from fastsprout.data.types import Valuable
from fastsprout.data.utils.iterable import achain

from ..protocols.owners import (
    ConfiguredPatchOwnable,
    ConfiguredUpdateOwnable,
    EntityOwnable,
    PatchOwnable,
    QueryOwnable,
    UpdateOwnable,
)
from .batches import batch_stream
from .payloads import materialize, prepare_upsert, prepare_write

__all__ = ["bulk_patch", "bulk_update", "bulk_upsert"]

E = TypeVar("E", bound=Entitieable)
R = TypeVar("R", bound=Valuable | Entitieable, default=E)
U = TypeVar("U", bound=Schema | Entitieable, default=E)
P = TypeVar("P", bound=Schema | Entitieable, default=E)


@overload
def bulk_update(
    self: ConfiguredUpdateOwnable[E, R, U],
    entities: AnyIterable[tuple[IdentificatorType, E | U]],
    /,
    *,
    datar: DataR = Depends(),
    partial: bool = False,
) -> AsyncCommonStreamable[R]: ...


@overload
def bulk_update(
    self: UpdateOwnable[E, R, U],
    entities: AnyIterable[E],
    /,
    *,
    datar: DataR = Depends(),
) -> AsyncCommonStreamable[R]: ...


@overload
def bulk_update(
    self: UpdateOwnable[E, R, U],
    entities: AnyIterable[tuple[IdentificatorType, E | U]],
    /,
    *,
    datar: DataR = Depends(),
    partial: bool = False,
) -> AsyncCommonStreamable[R]: ...


@batch_stream
async def bulk_update(
    self: ConfiguredUpdateOwnable[E, R, U] | UpdateOwnable[E, R, U],
    entities: AnyIterable[E | tuple[IdentificatorType, E | U]],
    /,
    *,
    datar: DataR = Depends(),
    partial: bool = False,
) -> list[R]:
    prepared: list[E] = []
    async for item in achain(entities):
        if isinstance(item, tuple):
            key, data = item
            entity = await prepare_write(
                self.entity,
                key,
                data,
                self.update_schema,
                datar,
                partial=partial,
                merge_missing=partial,
            )
        else:
            entity = await materialize(self.entity, item, datar, creating=False)
        prepared.append(entity)
    updated = await datar.ability(self.entity).bulk_update(prepared)
    return ordered_results(self, prepared, updated)


@overload
def bulk_patch(
    self: ConfiguredPatchOwnable[E, R, P],
    entities: AnyIterable[tuple[IdentificatorType, E | P]],
    /,
    *,
    datar: DataR = Depends(),
) -> AsyncCommonStreamable[R]: ...


@overload
def bulk_patch(
    self: PatchOwnable[E, R, P],
    entities: AnyIterable[tuple[IdentificatorType, E | P]],
    /,
    *,
    datar: DataR = Depends(),
) -> AsyncCommonStreamable[R]: ...


@batch_stream
async def bulk_patch(
    self: ConfiguredPatchOwnable[E, R, P] | PatchOwnable[E, R, P],
    entities: AnyIterable[tuple[IdentificatorType, E | P]],
    /,
    *,
    datar: DataR = Depends(),
) -> list[R]:
    prepared = [
        await prepare_write(
            self.entity,
            key,
            data,
            self.patch_schema,
            datar,
            partial=True,
            merge_missing=self.patch_schema is self.entity,
        )
        async for key, data in achain(entities)
    ]
    updated = await datar.ability(self.entity).bulk_update(prepared)
    return ordered_results(self, prepared, updated)


@batch_stream
async def bulk_upsert(
    self: EntityOwnable[E, R],
    entities: AnyIterable[E],
    /,
    *,
    datar: DataR = Depends(),
) -> list[R]:
    prepared = [
        await prepare_upsert(self.entity, entity, datar)
        async for entity in achain(entities)
    ]
    results = await datar.ability(self.entity).bulk_upsert(prepared)
    return ordered_results(self, prepared, results)


def ordered_results(
    self: QueryOwnable[E, R], prepared: Sequence[E], results: Iterable[E]
) -> list[R]:
    by_id = {entity.id: entity for entity in results}
    return [
        project_read(by_id[entity.id], self.read_schema) for entity in prepared
    ]
