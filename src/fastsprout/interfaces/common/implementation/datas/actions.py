"""Build actions for enabled DataS operations."""

from collections.abc import Awaitable, Callable, Iterator
from inspect import Parameter, Signature, getattr_static

from pydantic import BaseModel, ValidationError, create_model

from fastsprout.actions.action import FunctionAction
from fastsprout.actions.service import DataS
from fastsprout.actions.service.datas import Page
from fastsprout.actions.service.datas.join import declared_joins
from fastsprout.core import Depends, Schema, UndefinedType
from fastsprout.core.action import CallableActionable
from fastsprout.core.dto.base import DTO
from fastsprout.core.dto.conversion import field_names
from fastsprout.core.exceptions import FastSproutError, FastSproutLookupError
from fastsprout.data import DataR
from fastsprout.data.entity import Entitieable
from fastsprout.data.types import Valuable

from ...declaration import (
    ActionGroup,
    Binding,
    BoundAction,
    GroupActionBinding,
    bindings,
)
from ..contract import publish_signature
from ..crud import CrudBodyError, convert_body, projected_model
from .bulk import bulk_action
from .operations import OPERATIONS, CrudOperation
from .read import CrudRead, read_model

__all__ = ["CRUD_ACTION", "CRUD_BINDING"]

CRUD_ACTION = Binding()


def body_schema[
    Entity: Entitieable,
    Read: Valuable | Entitieable,
    Create: Schema | Entitieable,
    Update: Schema | Entitieable,
    Patch: Schema | Entitieable,
    CreateMode: UndefinedType | None,
](
    service: DataS[Entity, Read, Create, Update, Patch, CreateMode],
    entity: type[BaseModel],
    operation: CrudOperation,
) -> type[BaseModel] | None:
    if operation.schema is None:
        return None
    configured = getattr(service, operation.schema)
    if configured is entity:
        names = field_names(service.entity, "write") | (
            {"id"} if operation.operation == "bulk_upsert" else set()
        )
    elif issubclass(configured, DTO):
        names = field_names(configured, "write")
    elif issubclass(configured, BaseModel):
        return configured_body_schema(configured, operation)
    else:
        raise FastSproutError(
            f"DataS CRUD {operation.operation} requires a validated body schema"
        )
    return projected_model(
        entity,
        names,
        operation.schema.removesuffix("_schema").capitalize(),
        optional_fields=operation.operation in {"update", "bulk_update"}
        or (operation.operation == "bulk_patch" and configured is entity),
    )


def configured_body_schema(
    configured: type[BaseModel], operation: CrudOperation
) -> type[BaseModel]:
    if operation.operation not in {"update", "bulk_update"}:
        return configured
    return projected_model(
        configured,
        frozenset(configured.model_fields),
        "Update",
        optional_fields=True,
    )


def operation_signature(
    operation: CrudOperation,
    key: object,
    body: type[BaseModel] | None,
    result: object,
    *,
    joins: bool,
    filters: type[BaseModel] | None = None,
) -> Signature:
    parameters = []
    if filters is not None:
        parameters.append(
            Parameter(
                "filters",
                Parameter.KEYWORD_ONLY,
                annotation=filters,
            )
        )
    if operation.item:
        parameters.append(
            Parameter("id", Parameter.KEYWORD_ONLY, annotation=key)
        )
    if body is not None:
        parameters.append(
            Parameter("body", Parameter.KEYWORD_ONLY, annotation=body)
        )
    if joins:
        parameters.append(
            Parameter(
                "datar",
                Parameter.KEYWORD_ONLY,
                annotation=DataR,
                default=Depends(),
            )
        )
    return Signature(parameters, return_annotation=result)


def page_schema[Item](
    page: type[Page[Item]], read: type[BaseModel]
) -> type[BaseModel]:
    if page is not Page:
        return create_model(
            f"{page.__name__}Read",
            __base__=page,
            items=(list.__class_getitem__(read), ...),
        )
    model = Page.__class_getitem__(read)
    if not isinstance(model, type):
        raise FastSproutError("DataS CRUD could not build the page schema")
    return model


async def invoke_crud(
    call: Callable[..., Awaitable[object]],
    args: list[object],
    *,
    partial: bool,
) -> object:
    if not partial:
        return await call(*args)
    try:
        return await call(*args, partial=True)
    except ValidationError as error:
        raise CrudBodyError(error) from error


def operation_action[
    Entity: Entitieable,
    Read: Valuable | Entitieable,
    Create: Schema | Entitieable,
    Update: Schema | Entitieable,
    Patch: Schema | Entitieable,
    CreateMode: UndefinedType | None,
](
    service: DataS[Entity, Read, Create, Update, Patch, CreateMode],
    operation: CrudOperation,
    body: type[BaseModel] | None,
    read: CrudRead[Entity],
    key: object,
) -> CallableActionable[..., object]:
    bulk = bulk_action(service, operation.operation, body, read, key)
    if bulk is not None:
        return bulk
    call: Callable[..., Awaitable[object]] = getattr(
        service, operation.operation
    )
    listing = operation.operation == "list"
    result_model = (
        page_schema(service.page_schema, read.model) if listing else read.model
    )
    deletes = operation.operation == "delete"
    configured: type = getattr(service, operation.schema or "entity")

    async def invoke(**values: object) -> object:
        payload = values.pop("body", None)
        datar = values.pop("datar", None)
        args = list(values.values())
        partial = operation.operation == "update"
        if isinstance(payload, BaseModel):
            args.append(convert_body(payload, configured, partial=partial))
        result = (
            await call(**values)
            if listing
            else await invoke_crud(call, args, partial=partial)
        )
        if result is None or (deletes and result == 0):
            raise FastSproutLookupError("Resource not found")
        return (
            None
            if deletes
            else await read.serialize(result, result_model, datar)
        )

    invoke.__name__ = operation.operation
    publish_signature(
        invoke,
        operation_signature(
            operation,
            key,
            body,
            None if deletes else result_model,
            filters=service.filter_schema if listing else None,
            joins=bool(read.joins) and not deletes,
        ),
    )
    return FunctionAction(invoke).bind_owner(service)


def enabled_operations[
    Entity: Entitieable,
    Read: Valuable | Entitieable,
    Create: Schema | Entitieable,
    Update: Schema | Entitieable,
    Patch: Schema | Entitieable,
    CreateMode: UndefinedType | None,
](
    service: DataS[Entity, Read, Create, Update, Patch, CreateMode],
) -> Iterator[CrudOperation]:
    for entry in OPERATIONS:
        native = getattr_static(type(service), entry.operation)
        if entry.operation not in service.operations or any(bindings(native)):
            continue
        if (
            entry.operation != "patch"
            or service.patch_schema is not service.entity
        ):
            yield entry


def validated_entity(entity: type) -> type[BaseModel]:
    if not issubclass(entity, BaseModel):
        raise FastSproutError("DataS CRUD requires a validated DataS entity")
    return entity


def crud_actions(
    owner: object,
    groups: tuple[ActionGroup, ...],
) -> Iterator[BoundAction]:
    if not isinstance(owner, DataS):
        raise FastSproutError("CRUD requires a DataS service")
    operations = tuple(enabled_operations(owner))
    if not operations:
        return
    entity = validated_entity(owner.entity)
    readable = field_names(owner.read_schema, "read")
    joins = declared_joins(owner.joins, owner.entity, readable)
    read = CrudRead(
        read_model(entity, readable, joins)
        if joins
        else projected_model(entity, readable, "Read"),
        joins,
    )
    key = entity.model_fields["id"].annotation
    bodies: dict[str | None, type[BaseModel] | None] = {}
    for entry in operations:
        if entry.schema not in bodies:
            bodies[entry.schema] = body_schema(owner, entity, entry)
        body = bodies[entry.schema]
        action = operation_action(owner, entry, body, read, key)
        yield BoundAction(action, entry.operation, groups, (CRUD_ACTION,))


CRUD_BINDING = GroupActionBinding(crud_actions)
