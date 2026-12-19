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
    if operation == "bulk_create" and body is not None:
        return bulk_create_action(service, body, read)
    if operation == "bulk_update" and body is not None:
        return bulk_update_action(service, body, read, key)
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
) -> CallableActionable[..., object]:
    async def invoke(
        body: list[BaseModel], datar: DataR = Depends()
    ) -> list[BaseModel]:
        items = [convert_body(item, service.create_schema) for item in body]
        created = await service.bulk_create(items, datar=datar).to_list()
        return await serialize_bulk(read, created, service.entity, datar)

    invoke.__name__ = "bulk_create"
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
) -> CallableActionable[..., object]:
    item_model = create_model(
        f"{body.__name__}Bulk", __base__=(body, BulkItem), id=(key, ...)
    )
    update_model = body

    async def invoke(
        body: list[BulkItem], datar: DataR = Depends()
    ) -> list[BaseModel]:
        items = [
            (
                item.id,
                convert_body(
                    update_model.model_validate(
                        item.model_dump(
                            exclude={"id"}, exclude_unset=True, by_alias=True
                        ),
                        by_name=True,
                    ),
                    service.update_schema,
                    partial=True,
                ),
            )
            for item in body
        ]
        try:
            updated = await service.bulk_update(
                items, datar=datar, partial=True
            ).to_list()
        except ValidationError as error:
            raise CrudBodyError(error) from error
        return await serialize_bulk(read, updated, service.entity, datar)

    invoke.__name__ = "bulk_update"
    publish_signature(
        invoke, bulk_signature(item_model, list.__class_getitem__(read.model))
    )
    return FunctionAction(invoke).bind_owner(service)
