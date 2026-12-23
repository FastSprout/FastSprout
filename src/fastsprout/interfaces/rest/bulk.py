"""Expose DataS bulk actions through REST."""

from collections.abc import Sequence
from inspect import Parameter, Signature

from pydantic import BaseModel, ValidationError, create_model

from fastsprout.actions.action import FunctionAction
from fastsprout.actions.service import DataS
from fastsprout.core import Depends, Schema, UndefinedType
from fastsprout.core.action import CallableActionable
from fastsprout.core.types import IdentificatorType
from fastsprout.data import DataR
from fastsprout.data.entity import Entitieable
from fastsprout.data.types import Valuable

from ..common.implementation.contract import publish_signature
from .crud_schema import CrudBodyError, CrudRead, convert_body

__all__ = ["bulk_action"]


class BulkItem(BaseModel):
    id: IdentificatorType


def bulk_action[
    Entity: Entitieable,
    Read: Valuable | Entitieable,
    Create: Schema | Entitieable,
    Update: Schema | Entitieable,
    Patch: Schema | Entitieable,
    CreateMode: UndefinedType | None,
](
    service: DataS[Entity, Read, Create, Update, Patch, CreateMode],
    operation: str,
    body: type[BaseModel] | None,
    read: CrudRead[Entity],
    key: object,
) -> CallableActionable[..., object] | None:
    if operation in {"bulk_create", "bulk_upsert"} and body is not None:
        return bulk_create_action(
            service, body, read, upsert=operation == "bulk_upsert"
        )
    if operation in {"bulk_update", "bulk_patch"} and body is not None:
        return bulk_update_action(
            service, body, read, key, patch=operation == "bulk_patch"
        )
    if operation == "bulk_delete":
        return bulk_delete_action(service, key)
    return None


def bulk_signature(body: object, result: object) -> Signature:
    return Signature(
        [
            Parameter(
                "body",
                Parameter.KEYWORD_ONLY,
                annotation=list.__class_getitem__(body),
            ),
            Parameter(
                "datar",
                Parameter.KEYWORD_ONLY,
                annotation=DataR,
                default=Depends(),
            ),
        ],
        return_annotation=result,
    )


async def serialize_bulk[E: Entitieable](
    read: CrudRead[E],
    items: Sequence[object],
    entity: type[E],
    datar: DataR,
) -> list[BaseModel]:
    sources = [item for item in items if isinstance(item, entity)]
    if read.joins and len(sources) == len(items):
        rows = await read.rows(sources, datar)
        return [read.model.model_validate(row) for row in rows]
    return [await read.serialize(item, read.model, datar) for item in items]


def convert_bulk[T: Schema | Entitieable](
    items: list[BulkItem], model: type[BaseModel], configured: type[T]
) -> list[tuple[IdentificatorType, T]]:
    return [
        (
            item.id,
            convert_body(
                model.model_validate(
                    item.model_dump(
                        exclude={"id"}, exclude_unset=True, by_alias=True
                    ),
                    by_name=True,
                ),
                configured,
                partial=True,
            ),
        )
        for item in items
    ]


def bulk_create_action[
    Entity: Entitieable,
    Read: Valuable | Entitieable,
    Create: Schema | Entitieable,
    Update: Schema | Entitieable,
    Patch: Schema | Entitieable,
    CreateMode: UndefinedType | None,
](
    service: DataS[Entity, Read, Create, Update, Patch, CreateMode],
    body: type[BaseModel],
    read: CrudRead[Entity],
    *,
    upsert: bool,
) -> CallableActionable[..., object]:
    async def invoke(
        body: list[BaseModel], datar: DataR = Depends()
    ) -> list[BaseModel]:
        if upsert:
            entities = [convert_body(item, service.entity) for item in body]
            created = await service.bulk_upsert(entities, datar=datar).to_list()
        else:
            items = [convert_body(item, service.create_schema) for item in body]
            created = await service.bulk_create(items, datar=datar).to_list()
        return await serialize_bulk(read, created, service.entity, datar)

    invoke.__name__ = "bulk_upsert" if upsert else "bulk_create"
    publish_signature(
        invoke,
        bulk_signature(body, list.__class_getitem__(read.model)),
    )
    return FunctionAction(invoke).bind_owner(service)


def bulk_delete_action[
    Entity: Entitieable,
    Read: Valuable | Entitieable,
    Create: Schema | Entitieable,
    Update: Schema | Entitieable,
    Patch: Schema | Entitieable,
    CreateMode: UndefinedType | None,
](
    service: DataS[Entity, Read, Create, Update, Patch, CreateMode],
    key: object,
) -> CallableActionable[..., object]:
    async def invoke(
        body: list[IdentificatorType], datar: DataR = Depends()
    ) -> int:
        return await service.bulk_delete(body, datar=datar)

    invoke.__name__ = "bulk_delete"
    publish_signature(invoke, bulk_signature(key, int))
    return FunctionAction(invoke).bind_owner(service)


def bulk_update_action[
    Entity: Entitieable,
    Read: Valuable | Entitieable,
    Create: Schema | Entitieable,
    Update: Schema | Entitieable,
    Patch: Schema | Entitieable,
    CreateMode: UndefinedType | None,
](
    service: DataS[Entity, Read, Create, Update, Patch, CreateMode],
    body: type[BaseModel],
    read: CrudRead[Entity],
    key: object,
    *,
    patch: bool,
) -> CallableActionable[..., object]:
    item_model = create_model(
        f"{body.__name__}Bulk", __base__=(body, BulkItem), id=(key, ...)
    )
    update_model = body

    async def invoke(
        body: list[BulkItem], datar: DataR = Depends()
    ) -> list[BaseModel]:
        try:
            if patch:
                items = convert_bulk(body, update_model, service.patch_schema)
                updated = await service.bulk_patch(items, datar=datar).to_list()
            else:
                updates = convert_bulk(
                    body, update_model, service.update_schema
                )
                updated = await service.bulk_update(
                    updates, datar=datar, partial=True
                ).to_list()
        except ValidationError as error:
            raise CrudBodyError(error) from error
        return await serialize_bulk(read, updated, service.entity, datar)

    invoke.__name__ = "bulk_patch" if patch else "bulk_update"
    publish_signature(
        invoke, bulk_signature(item_model, list.__class_getitem__(read.model))
    )
    return FunctionAction(invoke).bind_owner(service)
