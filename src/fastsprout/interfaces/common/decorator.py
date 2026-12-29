"""Bind a service or a schema action without importing a transport SDK."""

from collections.abc import Callable
from typing import overload

from fastsprout.core.action import (
    ActionReturn,
    DeclaredActionable,
    FunctionActionable,
    MethodActionable,
)
from fastsprout.core.types.schema import Schema

from .declaration import Binding, prepare_action

__all__ = ["ActionBinding"]


class ActionBinding(Binding):
    """Expose a service or a schema-based action in an interface."""

    @overload
    def __call__[T](self, target: type[T], /) -> type[T]: ...

    @overload
    def __call__[**P, R](
        self, target: DeclaredActionable[P, R], /
    ) -> DeclaredActionable[P, R]: ...

    @overload
    def __call__[I: Schema, R: ActionReturn](
        self, target: FunctionActionable[[I], R], /
    ) -> DeclaredActionable[[I], R]: ...

    @overload
    def __call__[R: ActionReturn](
        self, target: FunctionActionable[[], R], /
    ) -> DeclaredActionable[[], R]: ...

    @overload
    def __call__[Owner, I: Schema, R: ActionReturn](
        self, target: MethodActionable[Owner, [I], R], /
    ) -> Callable[[Owner, I], R]: ...

    @overload
    def __call__[Owner, R: ActionReturn](
        self, target: MethodActionable[Owner, [], R], /
    ) -> Callable[[Owner], R]: ...

    def __call__(self, target: object, /) -> object:
        """Expose an action or a service in the selected interface."""
        return self.bind(target)

    def bind(self, target: object) -> object:
        return prepare_action(target, self)
