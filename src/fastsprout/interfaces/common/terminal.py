"""Declare a terminal interface without importing its UI toolkit."""

from collections.abc import Callable
from typing import overload

from fastsprout.core import FastSproutError
from fastsprout.core.action import (
    ActionReturn,
    DeclaredActionable,
    FunctionActionable,
    MethodActionable,
)
from fastsprout.core.types.schema import Schema

from .declaration import Binding, prepare_action

__all__ = ["CLIUsageError", "TerminalBinding", "cli_binding"]


class TerminalBinding(Binding):
    """Expose a service or a schema-based action in a terminal."""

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
        """Expose an action or a service in the selected terminal interface."""
        return prepare_action(target, self)


cli_binding: TerminalBinding = TerminalBinding()


class CLIUsageError(FastSproutError):
    """Invalid terminal input."""
