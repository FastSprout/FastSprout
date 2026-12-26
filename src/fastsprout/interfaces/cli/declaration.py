"""Mark native actions for command discovery."""

from collections.abc import Callable
from contextvars import ContextVar
from typing import overload

from fastsprout.core.action import (
    ActionReturn,
    DeclaredActionable,
    FunctionActionable,
    MethodActionable,
)
from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.schema import Schema

from ..common.declaration import Binding, prepare_action

__all__ = ["CliUsageError", "arguments", "cli", "command"]

command: Binding = Binding()
arguments: ContextVar[tuple[str, ...]] = ContextVar("cli_arguments")


class CliUsageError(FastSproutError):
    """Invalid terminal input."""


@overload
def cli[T](target: type[T], /) -> type[T]: ...


@overload
def cli[I: Schema, R: ActionReturn](
    target: FunctionActionable[[I], R], /
) -> DeclaredActionable[[I], R]: ...


@overload
def cli[R: ActionReturn](
    target: FunctionActionable[[], R], /
) -> DeclaredActionable[[], R]: ...


@overload
def cli[Owner, I: Schema, R: ActionReturn](
    target: MethodActionable[Owner, [I], R], /
) -> Callable[[Owner, I], R]: ...


@overload
def cli[Owner, R: ActionReturn](
    target: MethodActionable[Owner, [], R], /
) -> Callable[[Owner], R]: ...


def cli(target: object, /) -> object:
    """Expose an action or a service as a command."""
    return prepare_action(target, command)
