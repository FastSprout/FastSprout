"""Bind an action to an HTTP or WebSocket operation."""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum
from http import HTTPMethod
from inspect import getattr_static
from typing import (
    TYPE_CHECKING,
    Generic,
    Literal,
    Unpack,
    overload,
)

from typing_extensions import TypeVar

from fastsprout.actions.action.decorator_action import (
    ActionGroupDependency,
)
from fastsprout.actions.service.datas.types import DataSOperation
from fastsprout.core.action import (
    ActionReturn,
    CallableActionable,
    DeclaredActionable,
    FunctionActionable,
    IteratorActionable,
    MethodActionable,
)
from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.fields.metaclass import read_annotations
from fastsprout.core.types.schema import Schema

from ..common import Binding, Operation
from ..common.declaration import (
    OperationBinding,
    attach_binding,
    prepare_action,
)
from .options import (
    RouteOptions,
    WebSocketOptions,
    require_group,
    rest_operations,
)
from .status import HttpStatus

if TYPE_CHECKING:
    from fastapi import BackgroundTasks
    from fastapi.params import Depends as DependsClass
    from starlette.responses import Response
    from starlette.websockets import WebSocket

    from .declaration import RestDeclaration
else:
    # At runtime Core supplies the marker even when FastAPI is unavailable.
    # pylint: disable-next=local-import
    from fastsprout.core.depends import DependsClass

__all__ = ["UNSET", "RouteBinding", "Unset"]


class Unset(Enum):
    TOKEN = 0


UNSET = Unset.TOKEN


def service_dependencies(target: type) -> list[DependsClass]:
    fields = {
        name: annotation
        for base in reversed(target.__mro__)
        for name, annotation in read_annotations(dict(vars(base))).items()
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
        operations: set[DataSOperation]
        | frozenset[DataSOperation]
        | None = None,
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
        self.operations: frozenset[DataSOperation] | None = rest_operations(
            operations, method, kind, websocket
        )
        self.route_options: RouteOptions = options

    def prepare_group(self, target: type) -> None:
        """Prepare interface-specific group declarations."""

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
        self, target: classmethod[Owner, [I], R], /
    ) -> CallableActionable[[I], R]: ...

    @overload
    def __call__[Owner, R: ActionReturn](
        self, target: classmethod[Owner, [], R], /
    ) -> CallableActionable[[], R]: ...

    @overload
    def __call__[Owner, I: Schema, R: ActionReturn](
        self, target: FunctionActionable[[type[Owner], I], R], /
    ) -> DeclaredActionable[[type[Owner], I], R]: ...

    @overload
    def __call__[I: Schema, R: ActionReturn](
        self, target: FunctionActionable[[I], R], /
    ) -> DeclaredActionable[[I], R]: ...

    @overload
    def __call__[Owner, I: Schema, R: ActionReturn](
        self, target: FunctionActionable[[Owner, I], R], /
    ) -> Callable[[Owner, I], R]: ...

    @overload
    def __call__[Owner, R: ActionReturn](
        self, target: MethodActionable[Owner, [], R], /
    ) -> Callable[[Owner], R]: ...

    @overload
    def __call__[R: ActionReturn](
        self, target: FunctionActionable[[], R], /
    ) -> DeclaredActionable[[], R]: ...

    @overload
    def __call__[I: Schema, R: ActionReturn](
        self, target: staticmethod[[I], R], /
    ) -> staticmethod[[I], R]: ...

    @overload
    def __call__[R: ActionReturn](
        self, target: staticmethod[[], R], /
    ) -> staticmethod[[], R]: ...

    @overload
    def __call__[I: Schema, O: Schema](
        self, target: IteratorActionable[I, O], /
    ) -> IteratorActionable[I, O]: ...

    @overload
    def __call__[I: Schema, R: ActionReturn](
        self, target: CallableActionable[[I], R], /
    ) -> CallableActionable[[I], R]: ...

    @overload
    def __call__[R: ActionReturn](
        self, target: CallableActionable[[], R], /
    ) -> CallableActionable[[], R]: ...

    @overload
    def __call__(
        self: RestDeclaration,
        /,
        *,
        operations: set[DataSOperation] | frozenset[DataSOperation],
        status_code: HttpStatus | None = None,
        response_class: type[Response] | None = None,
        **options: Unpack[RouteOptions],
    ) -> RestDeclaration: ...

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
        operations: set[DataSOperation]
        | frozenset[DataSOperation]
        | None = None,
        **options: Unpack[RouteOptions],
    ) -> object:
        if target is None:
            return type(self)(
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
                operations=self.operations
                if operations is None
                else operations,
                **(self.route_options | options),
            )
        require_group(target, self.operations)
        if isinstance(target, type):
            self.prepare_group(target)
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
                operations=self.operations,
                **(self.route_options | options),
            ),
        )
