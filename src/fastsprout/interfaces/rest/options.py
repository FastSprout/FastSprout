"""Options shared by REST declarations and route registration."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from enum import Enum
from http import HTTPMethod
from typing import TYPE_CHECKING, TypedDict

from fastsprout.actions.service.datas.types import (
    DataSOperation,
    check_operations,
)
from fastsprout.core.exceptions import FastSproutError, FastSproutTypeError

from ..common import Operation

if TYPE_CHECKING:
    from fastapi.params import Depends
    from fastapi.routing import APIRoute
    from fastapi.types import IncEx
    from starlette.routing import BaseRoute

    from fastsprout.actions.service.datas.protocols.joinable import Joinable
    from fastsprout.actions.service.datas.types import Page
    from fastsprout.core.depends import DependsClass
    from fastsprout.core.fields.visibility import EntityVisibility
    from fastsprout.core.types.schema import Schema
    from fastsprout.data.entity import Entitieable

__all__ = [
    "DataSOptions",
    "FormLimits",
    "RouteOptions",
    "WebSocketOptions",
    "require_group",
    "rest_operations",
]


def rest_operations(
    operations: set[DataSOperation] | frozenset[DataSOperation] | None,
    method: HTTPMethod | None,
    kind: Operation | None,
    websocket: bool,
) -> frozenset[DataSOperation] | None:
    if operations is None:
        return None
    if not isinstance(operations, (set, frozenset)):
        raise FastSproutTypeError("operations must be a set of operation names")
    selected = frozenset(operations)
    check_operations(selected)
    if method is not None or kind is not None or websocket:
        raise FastSproutError("operations can only configure a REST service")
    return selected


def require_group(
    target: object, operations: frozenset[DataSOperation] | None
) -> None:
    if operations is not None and not isinstance(target, type):
        raise FastSproutError("operations can only configure a REST service")


class DataSOptions[E: Entitieable, R](TypedDict, total=False):
    read_schema: type[Schema | EntityVisibility] | None
    create_schema: type[Schema | EntityVisibility] | None
    update_schema: type[Schema | EntityVisibility] | None
    patch_schema: type[Schema | EntityVisibility] | None
    page: type[Page[R]] | None
    dependencies: Sequence[DependsClass] | None
    operations: frozenset[DataSOperation] | None
    chunk_size: int | None
    joins: tuple[Joinable[E], ...]


class WebSocketOptions(TypedDict, total=False):
    name: str | None
    dependencies: Sequence[Depends] | None


class FormLimits(TypedDict, total=False):
    max_fields: int
    max_files: int
    max_part_size: int


class RouteOptions(TypedDict, total=False):
    tags: list[str | Enum] | None
    dependencies: Sequence[Depends] | None
    summary: str | None
    description: str | None
    response_description: str
    responses: dict[int | str, dict[str, object]] | None
    deprecated: bool | None
    operation_id: str | None
    response_model_include: IncEx | None
    response_model_exclude: IncEx | None
    response_model_by_alias: bool
    response_model_exclude_unset: bool
    response_model_exclude_defaults: bool
    response_model_exclude_none: bool
    name: str | None
    route_class_override: type[APIRoute] | None
    include_in_schema: bool
    callbacks: list[BaseRoute] | None
    openapi_extra: dict[str, object] | None
    generate_unique_id_function: Callable[[APIRoute], str]
    strict_content_type: bool
    max_body_size: int | None
    form_limits: FormLimits | None
