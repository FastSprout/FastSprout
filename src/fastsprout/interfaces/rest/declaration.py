"""Declare HTTP exposure without importing an HTTP server."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from http import HTTPMethod
from types import new_class
from typing import (
    TYPE_CHECKING,
    Literal,
    Unpack,
    cast,
)

from fastsprout.actions.action.decorator_action import (
    decorate_action_group,
)
from fastsprout.actions.service import DataS
from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.identificable import IdentificatableType
from fastsprout.data.entity import Entitieable

from ..common import Binding, Operation
from ..common.declaration import (
    GroupActionBinding,
    attach_binding,
    bindings,
)
from .binding import UNSET, RouteBinding, Unset
from .crud import crud_actions
from .options import DataSOptions, RouteOptions, WebSocketOptions
from .status import HttpStatus

if TYPE_CHECKING:
    from starlette.responses import Response

__all__ = [
    "UNSET",
    "RestDeclaration",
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


class RestDeclaration(RouteBinding[bool]):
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
        if self.operations is not None and not issubclass(target, DataS):
            raise FastSproutError("REST operations require a DataS service")
        if issubclass(target, DataS) and CRUD_BINDING not in bindings(target):
            attach_binding(target, CRUD_BINDING)

    @staticmethod
    def datas[T, E: Entitieable, R](
        entity: type[E],
        /,
        **options: Unpack[DataSOptions[E, R]],
    ) -> Callable[[type[T]], type[T]]:
        """Expose the enabled standard operations of a DataS service."""
        if not isinstance(entity, type) or not issubclass(entity, Entitieable):
            raise FastSproutError(
                "@rest.datas entity must be a FastSprout entity"
            )
        unknown = options.keys() - DataSOptions.__annotations__.keys()
        if unknown:
            raise FastSproutError(
                f"Unknown DataS options: {', '.join(sorted(unknown))}"
            )

        def expose(service: type[T]) -> type[T]:
            return expose_datas(service, entity=entity, options=options)

        return expose

    @staticmethod
    def websocket(
        path: str | None = None, **options: Unpack[WebSocketOptions]
    ) -> RouteBinding[Literal[True]]:
        return RouteBinding[Literal[True]](path=path, websocket=True, **options)


def datas_service[T, ID: IdentificatableType, Resource](
    service: type[T], entity: type[Entitieable[ID, Resource]]
) -> type[T]:
    if not isinstance(service, type) or service is DataS:
        raise FastSproutError("@rest.datas must decorate a service class")
    if not issubclass(service, DataS):
        decorate_action_group(service)
        service = cast(
            type[T],
            new_class(
                service.__name__,
                (service, DataS),
                exec_body=lambda namespace: namespace.update(
                    __module__=service.__module__,
                    __qualname__=service.__qualname__,
                    __doc__=service.__doc__,
                ),
            ),
        )
    type.__setattr__(service, "entity_type", entity)
    return service


def expose_datas[T, E: Entitieable, R](
    service: type[T],
    *,
    entity: type[E],
    options: DataSOptions[E, R],
) -> type[T]:
    service = datas_service(service, entity)
    for name, value in options.items():
        if value is not None or name.endswith("_schema"):
            setattr(service, "page_schema" if name == "page" else name, value)
    if CRUD_BINDING not in bindings(service):
        attach_binding(service, CRUD_BINDING)
    return service


def crud_route(
    method: HTTPMethod, path: str, status: HttpStatus | None
) -> Binding:
    responses: dict[int | str, dict[str, object]] | None = (
        {404: {"description": "Not found"}} if path.endswith("/{id}") else None
    )
    return RouteBinding(method, path, status_code=status, responses=responses)


CRUD_BINDING = GroupActionBinding(
    partial(crud_actions, route=crud_route, route_type=RouteBinding)
)

rest: RestDeclaration = RestDeclaration()
