"""Project writable fields and keep DataS identifiers out of form input."""

from typing import cast

from pydantic import BaseModel, Field, create_model

from fastsprout.core import FastSproutError
from fastsprout.core.dto.conversion import field_names

from ...common.implementation.crud import convert_body, projected_model
from ..protocols.recordable import Recordable

__all__ = ["write_model", "write_records"]


def item_model(service: Recordable, operation: str) -> type[BaseModel]:
    name = operation.removeprefix("bulk_")
    configured = getattr(service, name + "_schema", service.entity)
    if not issubclass(configured, BaseModel):
        raise FastSproutError(f"Expected a Pydantic schema for {operation}")
    model = cast(type[BaseModel], configured)
    if configured is not service.entity:
        return model
    names = field_names(service.entity, "write")
    if name == "upsert":
        names = names | {"id"}
    return projected_model(
        model,
        names,
        name.title(),
        optional_fields=name in {"patch", "update"},
    )


def write_model(service: Recordable, operation: str) -> type[BaseModel]:
    model = item_model(service, operation)
    if operation in {"bulk_create", "bulk_upsert"}:
        return create_model(
            "BatchSchema",
            items=(list.__class_getitem__(model), Field(min_length=1)),
        )
    return model


async def write_records(
    service: Recordable,
    operation: str,
    keys: list[object],
    data: BaseModel | None,
) -> None:
    method = getattr(service, operation)
    bulk = operation.startswith("bulk_")
    if data is None:
        result = method(keys if bulk else keys[0])
    else:
        name = operation.removeprefix("bulk_")
        schema = getattr(service, name + "_schema", service.entity)
        if operation in {"bulk_create", "bulk_upsert"}:
            result = method(
                [
                    convert_body(row, schema)
                    for row in getattr(data, "items", ())
                ]
            )
        elif name in {"create", "upsert"}:
            result = method(convert_body(data, schema))
        else:
            item = convert_body(data, schema, partial=True)
            kwargs = {"partial": True} if name == "update" else {}
            result = (
                method([(key, item) for key in keys], **kwargs)
                if bulk
                else method(keys[0], item, **kwargs)
            )
    if bulk and data is not None:
        await result.to_list()
    else:
        await result
