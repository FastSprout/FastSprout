"""Declare HTTP exposure without importing an HTTP server."""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum
from functools import partial
from http import HTTPMethod
from inspect import getattr_static
from types import new_class
from typing import (
    TYPE_CHECKING,
    Generic,
    Literal,
    Never,
    Unpack,
    cast,
    overload,
)

from typing_extensions import TypeVar

from fastsprout.actions.action.decorator_action import (
    ActionGroupDependency,
    decorate_action_group,
)
from fastsprout.actions.service import DataS
from fastsprout.core.action import (
    ActionReturn,
    CallableActionable,
    DeclaredActionable,
    FunctionActionable,
    MethodActionable,
)
from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.identificable import IdentificatableType
from fastsprout.core.types.schema import Schema
from fastsprout.data.entity import Entitieable

from ..common import Binding, Operation
from ..common.declaration import (
    GroupActionBinding,
    OperationBinding,
    attach_binding,
    bindings,
    prepare_action,
)
from ..common.implementation.validation import validate_group
from .crud import crud_actions
from .options import DataSOptions, RouteOptions, WebSocketOptions
from .status import HttpStatus

if TYPE_CHECKING:
    from fastapi import BackgroundTasks
    from fastapi.params import Depends as DependsClass
    from starlette.responses import Response
    from starlette.websockets import WebSocket
else:
    from fastsprout.core.depends import DependsClass

__all__ = ["UNSET", "RouteBinding", "RouteOptions", "Unset", "rest"]


class Unset(Enum):
    TOKEN = 0


UNSET = Unset.TOKEN


def service_dependencies(target: type) -> list[DependsClass]:
    fields = {
        name: annotation
        for base in reversed(target.__mro__)
        for name, annotation in vars(base).get("__annotations__", {}).items()
    }
    dependencies: list[DependsClass] = []
    for name, annotation in fields.items():
        if annotation not in (None, type(None), "None"):
            continue
        marker = getattr_static(target, name, None)
        if isinstance(marker, ActionGroupDependency):
            marker = marker.marker
        if isinstance(marker, DependsClass):
            dependencies.append(marker)
    return dependencies


WebSocketT = TypeVar("WebSocketT", bound=bool, default=bool, covariant=True)


class RouteBinding(Binding, Generic[WebSocketT]):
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
    def __call__[R: ActionReturn](
        self: RouteBinding[Literal[True]],
        target: FunctionActionable[[WebSocket], R],
        /,
    ) -> DeclaredActionable[[WebSocket], R]: ...

    @overload
    def __call__[I: Schema, R: ActionReturn](
        self, target: FunctionActionable[[I, BackgroundTasks], R], /
    ) -> DeclaredActionable[[I, BackgroundTasks], R]: ...

    @overload
    def __call__[R: ActionReturn](
        self, target: FunctionActionable[[BackgroundTasks], R], /
    ) -> DeclaredActionable[[BackgroundTasks], R]: ...

    @overload
    def __call__[T](self, target: type[T], /) -> type[T]: ...

    @overload
    def __call__[Owner, I: Schema, R: ActionReturn](
        self, target: MethodActionable[Owner, [I], R], /
    ) -> Callable[[Owner, I], R]: ...

    @overload
    def __call__[Owner, R: ActionReturn](
        self, target: MethodActionable[Owner, [], R], /
    ) -> Callable[[Owner], R]: ...

    @overload
    def __call__[I: Schema, R: ActionReturn](
        self, target: FunctionActionable[[I], R], /
    ) -> DeclaredActionable[[I], R]: ...

    @overload
    def __call__[R: ActionReturn](
        self, target: FunctionActionable[[], R], /
    ) -> DeclaredActionable[[], R]: ...

    @overload
    def __call__[I: Schema, R: ActionReturn](
        self, target: CallableActionable[[I], R], /
    ) -> CallableActionable[[I], R]: ...

    @overload
    def __call__[R: ActionReturn](
        self, target: CallableActionable[[], R], /
    ) -> CallableActionable[[], R]: ...

    @overload
    def __call__[I: Schema, R: ActionReturn](
        self, target: classmethod[Never, [I], R] | staticmethod[[I], R], /
    ) -> classmethod[Never, [I], R] | staticmethod[[I], R]: ...

    @overload
    def __call__[R: ActionReturn](
        self, target: classmethod[Never, [], R] | staticmethod[[], R], /
    ) -> classmethod[Never, [], R] | staticmethod[[], R]: ...

    @overload
    def __call__(
        self,
        /,
        *,
        status_code: HttpStatus | None = None,
        response_class: type[Response] | None = None,
        **options: Unpack[RouteOptions],
    ) -> RouteBinding[WebSocketT]: ...

    def __call__(
        self,
        target: object = None,
        /,
        *,
        status_code: HttpStatus | Unset | None = UNSET,
        response_class: type[Response] | Unset | None = UNSET,
        **options: Unpack[RouteOptions],
    ) -> object:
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
        if isinstance(target, type):
            validate_group(target)
            dependencies = service_dependencies(target)
            if dependencies:
                options["dependencies"] = (
                    *(self.route_options.get("dependencies") or ()),
                    *dependencies,
                )
        if self.kind is not None:
            attach_binding(target, OperationBinding(self.kind))
        return prepare_action(
            target,
            RouteBinding(
                self.method,
                self.path,
                kind=self.kind,
                status_code=self.status_code,
                response_class=self.response_class,
                websocket=self.is_websocket,
                **(self.route_options | options),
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
    def datas[T, ID: IdentificatableType, Resource](
        entity: type[Entitieable[ID, Resource]],
        /,
        **options: Unpack[DataSOptions],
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

        return partial(expose_datas, entity=entity, options=options)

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


def expose_datas[T, ID: IdentificatableType, Resource](
    service: type[T],
    *,
    entity: type[Entitieable[ID, Resource]],
    options: DataSOptions,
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
