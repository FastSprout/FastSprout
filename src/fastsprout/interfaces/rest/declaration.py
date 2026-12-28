"""Declare HTTP exposure without importing an HTTP server."""

from __future__ import annotations

from http import HTTPMethod
from typing import (
    TYPE_CHECKING,
    Literal,
    Unpack,
)

from fastsprout.actions.service import DataS

from ..common import Operation
from ..common.datas import DataSInterface
from ..common.declaration import (
    attach_binding,
    bindings,
)
from ..common.implementation.datas.actions import CRUD_BINDING
from .binding import UNSET, RouteBinding, Unset
from .options import RouteOptions, WebSocketOptions
from .status import HttpStatus

if TYPE_CHECKING:
    from starlette.responses import Response

__all__ = [
    "UNSET",
    "RESTDeclaration",
    "RouteBinding",
    "RouteOptions",
    "Unset",
    "rest",
]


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


class RESTDeclaration(RouteBinding[bool], DataSInterface):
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

    def prepare_group(self, target: type) -> None:
        if issubclass(target, DataS) and CRUD_BINDING not in bindings(target):
            attach_binding(target, CRUD_BINDING)

    @staticmethod
    def websocket(
        path: str | None = None, **options: Unpack[WebSocketOptions]
    ) -> RouteBinding[Literal[True]]:
        return RouteBinding[Literal[True]](path=path, websocket=True, **options)


rest: RESTDeclaration = RESTDeclaration()
