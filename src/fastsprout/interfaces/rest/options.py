"""Options shared by REST declarations and route registration."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from enum import Enum
from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from fastapi.params import Depends
    from fastapi.routing import APIRoute
    from fastapi.types import IncEx
    from starlette.routing import BaseRoute

    from fastsprout.actions import Join
    from fastsprout.actions.service.datas.types import DataSOperation, Page
    from fastsprout.core.depends import DependsClass
    from fastsprout.core.fields.visibility import EntityVisibility
    from fastsprout.core.types import IdentificatorType
    from fastsprout.core.types.schema import Schema
    from fastsprout.data.entity import Entitieable

__all__ = ["DataSOptions", "FormLimits", "RouteOptions", "WebSocketOptions"]


class DataSOptions[E: Entitieable, R](TypedDict, total=False):
    read_schema: type[Schema | EntityVisibility] | None
    create_schema: type[Schema | EntityVisibility] | None
    update_schema: type[Schema | EntityVisibility] | None
    patch_schema: type[Schema | EntityVisibility] | None
    page: type[Page[R]] | None
    dependencies: Sequence[DependsClass] | None
    operations: frozenset[DataSOperation] | None
    chunk_size: int | None
    joins: tuple[Join[E, IdentificatorType], ...]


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
