"""Declare HTTP exposure without importing an HTTP server."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from enum import Enum
from http import HTTPMethod
from typing import TYPE_CHECKING, TypedDict, Unpack, overload

from fastsprout.core.exceptions import FastSproutError

from ..common import Binding, Operation, declare_action, operation
from .status import HttpStatus

if TYPE_CHECKING:
    from fastapi.params import Depends
    from fastapi.routing import APIRoute
    from fastapi.types import IncEx
    from starlette.responses import Response
    from starlette.routing import BaseRoute

__all__ = ["UNSET", "RouteBinding", "RouteOptions", "Unset", "rest"]


class Unset(Enum):
    TOKEN = 0


UNSET = Unset.TOKEN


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


class RouteBinding(Binding):
    def __init__(
        self,
        method: HTTPMethod | None = None,
        path: str | None = None,
        *,
        kind: Operation | None = None,
        status_code: HttpStatus | Unset | None = UNSET,
        response_class: type[Response] | Unset | None = UNSET,
        websocket: bool = False,
        **options: Unpack[RouteOptions],
    ) -> None:
        if websocket:
            unknown = options.keys() - WebSocketOptions.__annotations__.keys()
            if status_code is not UNSET:
                unknown.add("status_code")
            if response_class is not UNSET:
                unknown.add("response_class")
            if unknown:
                raise FastSproutError(
                    f"Unknown WebSocket options: {', '.join(sorted(unknown))}"
                )
        self.method = method
        self.path = path
        self.kind = kind
        self.status_code: HttpStatus | Unset | None = status_code
        self.response_class = response_class
        self.is_websocket = websocket
        self.route_options: RouteOptions = options

    @overload
    def __call__[TargetT](self, target: TargetT, /) -> TargetT: ...

    @overload
    def __call__(
        self,
        /,
        *,
        status_code: HttpStatus | None = None,
        response_class: type[Response] | None = None,
        **options: Unpack[RouteOptions],
    ) -> RouteBinding: ...

    def __call__[TargetT](
        self,
        target: TargetT | None = None,
        /,
        *,
        status_code: HttpStatus | Unset | None = UNSET,
        response_class: type[Response] | Unset | None = UNSET,
        **options: Unpack[RouteOptions],
    ) -> TargetT | RouteBinding:
        if target is None:
            return RouteBinding(
                self.method,
                self.path,
                kind=self.kind,
                status_code=self.status_code
                if status_code is UNSET
                else status_code,
                response_class=self.response_class
                if response_class is UNSET
                else response_class,
                websocket=self.is_websocket,
                **(self.route_options | options),
            )
        if self.kind is not None:
            operation(self.kind)(target)
        return declare_action(
            target,
            RouteBinding(
                self.method,
                self.path,
                kind=self.kind,
                status_code=self.status_code,
                response_class=self.response_class,
                websocket=self.is_websocket,
                **self.route_options,
            ),
        )


class RouteMethod:
    def __init__(self, method: HTTPMethod) -> None:
        self.method = method

    def __call__(
        self,
        path: str | None = None,
        *,
        status_code: HttpStatus | Unset | None = UNSET,
        response_class: type[Response] | Unset | None = UNSET,
        **options: Unpack[RouteOptions],
    ) -> RouteBinding:
        return RouteBinding(
            self.method,
            path,
            status_code=status_code,
            response_class=response_class,
            **options,
        )


class RestDeclaration(RouteBinding):
    """Expose a group or override the HTTP binding of one action."""

    query: RouteBinding = RouteBinding(kind=Operation.QUERY)

    get: RouteMethod = RouteMethod(HTTPMethod.GET)
    head: RouteMethod = RouteMethod(HTTPMethod.HEAD)
    options: RouteMethod = RouteMethod(HTTPMethod.OPTIONS)
    trace: RouteMethod = RouteMethod(HTTPMethod.TRACE)
    connect: RouteMethod = RouteMethod(HTTPMethod.CONNECT)
    post: RouteMethod = RouteMethod(HTTPMethod.POST)
    put: RouteMethod = RouteMethod(HTTPMethod.PUT)
    patch: RouteMethod = RouteMethod(HTTPMethod.PATCH)
    delete: RouteMethod = RouteMethod(HTTPMethod.DELETE)

    @staticmethod
    def websocket(
        path: str | None = None, **options: Unpack[WebSocketOptions]
    ) -> RouteBinding:
        return RouteBinding(path=path, websocket=True, **options)


rest: RestDeclaration = RestDeclaration()
