"""Expose DataS bulk actions through REST."""

from inspect import Parameter, Signature

from pydantic import BaseModel

from fastsprout.actions.action import FunctionAction
from fastsprout.actions.service import DataS
from fastsprout.core import Depends, Schema, UndefinedType
from fastsprout.core.action import CallableActionable
from fastsprout.data import DataR
from fastsprout.data.entity import Entitieable
from fastsprout.data.types import Valuable

from ..common.implementation.contract import publish_signature
from .crud_schema import CrudRead, convert_body

__all__ = ["bulk_create_action"]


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
        sources = [item for item in created if isinstance(item, service.entity)]
        if read.joins and len(sources) == len(created):
            rows = await read.rows(sources, datar)
            return [read.model.model_validate(row) for row in rows]
        return [
            await read.serialize(item, read.model, datar) for item in created
        ]

    invoke.__name__ = "bulk_create"
    publish_signature(
        invoke,
        Signature(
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
            return_annotation=list.__class_getitem__(read.model),
        ),
    )
    return FunctionAction(invoke).bind_owner(service)
