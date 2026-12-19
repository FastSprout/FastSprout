"""Translate enabled DataS operations into HTTP actions."""

from collections.abc import Awaitable, Callable, Iterator
from http import HTTPMethod
from inspect import Parameter, Signature, getattr_static
from typing import NamedTuple

from pydantic import BaseModel, ValidationError, create_model

from fastsprout.actions.action import FunctionAction
from fastsprout.actions.service import DataS
from fastsprout.actions.service.datas import Page
from fastsprout.actions.service.datas.join import declared_joins
from fastsprout.actions.service.datas.types import DataSOperation
from fastsprout.core import Depends, Schema, UndefinedType
from fastsprout.core.action import CallableActionable
from fastsprout.core.dto.base import DTO
from fastsprout.core.dto.conversion import field_names
from fastsprout.core.exceptions import FastSproutError, FastSproutLookupError
from fastsprout.data import DataR
from fastsprout.data.entity import Entitieable
from fastsprout.data.types import Valuable

from ..common import ActionGroup, Binding, BoundAction, bindings
from ..common.implementation.contract import group_name, publish_signature
from .bulk import bulk_create_action, bulk_delete_action
from .crud_schema import (
    CrudBodyError,
    CrudRead,
    convert_body,
    projected_model,
    read_model,
)
from .status import HttpStatus

__all__ = ["CRUD_ACTION", "crud_actions"]

CRUD_ACTION = Binding()


class CrudRoute(NamedTuple):
    operation: DataSOperation
    method: HTTPMethod
    item: bool
    schema: str | None = None
    status: HttpStatus | None = None
    suffix: str = ""


ROUTES = (
    CrudRoute("list", HTTPMethod.GET, False),
    CrudRoute(
        "create", HTTPMethod.POST, False, "create_schema", "HTTP_201_CREATED"
    ),
    CrudRoute("get", HTTPMethod.GET, True),
    CrudRoute("update", HTTPMethod.PUT, True, "update_schema"),
    CrudRoute("patch", HTTPMethod.PATCH, True, "patch_schema"),
    CrudRoute(
        "bulk_create",
        HTTPMethod.POST,
        False,
        "create_schema",
        "HTTP_201_CREATED",
        "/bulk",
    ),
    CrudRoute("bulk_delete", HTTPMethod.DELETE, False, suffix="/bulk"),
    CrudRoute("delete", HTTPMethod.DELETE, True, status="HTTP_204_NO_CONTENT"),
)


def resource_path(groups: tuple[ActionGroup, ...]) -> str:
    return "/" + "/".join(
        group_name(group.name).replace("_", "-") for group in groups
    )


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
    operation: CrudRoute,
) -> type[BaseModel] | None:
    if operation.schema is None:
        return None
    configured = getattr(service, operation.schema)
    if configured is entity:
        names = field_names(service.entity, "write")
    elif issubclass(configured, DTO):
        names = field_names(configured, "write")
    elif issubclass(configured, BaseModel):
        return configured_body_schema(configured, operation)
    else:
        raise FastSproutError(
            f"REST CRUD {operation.operation} requires a validated body schema"
        )
    return projected_model(
        entity,
        names,
        operation.schema.removesuffix("_schema").capitalize(),
        optional_fields=operation.operation == "update",
    )


def configured_body_schema(
    configured: type[BaseModel], operation: CrudRoute
) -> type[BaseModel]:
    if operation.operation != "update":
        return configured
    return projected_model(
        configured,
        frozenset(configured.model_fields),
        "Update",
        optional_fields=True,
    )


def route_signature(
    operation: CrudRoute,
    key: object,
    body: type[BaseModel] | None,
    result: object,
    *,
    joins: bool,
) -> Signature:
    parameters = []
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
        raise FastSproutError("REST CRUD could not build the page schema")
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


def route_action[
    Entity: Entitieable,
    Read: Valuable | Entitieable,
    Create: Schema | Entitieable,
    Update: Schema | Entitieable,
    Patch: Schema | Entitieable,
    CreateMode: UndefinedType | None,
](
    service: DataS[Entity, Read, Create, Update, Patch, CreateMode],
    operation: CrudRoute,
    body: type[BaseModel] | None,
    read: CrudRead[Entity],
    key: object,
) -> CallableActionable[..., object]:
    if operation.operation == "bulk_create" and body is not None:
        return bulk_create_action(service, body, read)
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
        result = await invoke_crud(call, args, partial=partial)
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
        route_signature(
            operation,
            key,
            body,
            None if deletes else result_model,
            joins=bool(read.joins) and not deletes,
        ),
    )
    return FunctionAction(invoke).bind_owner(service)


def enabled_routes[
    Entity: Entitieable,
    Read: Valuable | Entitieable,
    Create: Schema | Entitieable,
    Update: Schema | Entitieable,
    Patch: Schema | Entitieable,
    CreateMode: UndefinedType | None,
](
    service: DataS[Entity, Read, Create, Update, Patch, CreateMode],
    route_type: type[Binding],
) -> Iterator[CrudRoute]:
    for entry in ROUTES:
        native = getattr_static(type(service), entry.operation)
        if entry.operation not in service.operations or any(
            isinstance(binding, route_type) for binding in bindings(native)
        ):
            continue
        if (
            entry.operation != "patch"
            or service.patch_schema is not service.entity
        ):
            yield entry


def crud_actions(
    owner: object,
    groups: tuple[ActionGroup, ...],
    *,
    route: Callable[[HTTPMethod, str, HttpStatus | None], Binding],
    route_type: type[Binding],
) -> Iterator[BoundAction]:
    if not isinstance(owner, DataS):
        raise FastSproutError("@rest.datas requires a DataS service")
    routes = tuple(enabled_routes(owner, route_type))
    if not routes:
        return
    entity = owner.entity
    if not issubclass(entity, BaseModel):
        raise FastSproutError("REST CRUD requires a validated DataS entity")
    readable = field_names(owner.read_schema, "read")
    joins = declared_joins(owner.joins, owner.entity, readable)
    read = CrudRead(
        read_model(entity, readable, joins)
        if joins
        else projected_model(entity, readable, "Read"),
        joins,
    )
    path = resource_path(groups)
    key = entity.model_fields["id"].annotation
    for entry in routes:
        body = body_schema(owner, entity, entry)
        action = (
            bulk_delete_action(owner, key)
            if entry.operation == "bulk_delete"
            else route_action(owner, entry, body, read, key)
        )
        url = f"{path}/{{id}}" if entry.item else f"{path}{entry.suffix}"
        yield BoundAction(
            action,
            entry.operation,
            groups,
            (route(entry.method, url, entry.status), CRUD_ACTION),
        )
