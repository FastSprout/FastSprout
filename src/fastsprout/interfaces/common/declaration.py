"""Metadata attached to native actions without importing a transport."""

from collections.abc import Awaitable, Callable, Iterator
from enum import StrEnum, auto
from importlib import import_module
from inspect import iscoroutinefunction

__all__ = [
    "BINDINGS",
    "Binding",
    "Operation",
    "OperationBinding",
    "bindings",
    "declare",
    "declare_action",
    "operation",
]

BINDINGS = "__interface_bindings__"


class Binding:
    """Base for passive transport metadata."""

    __slots__ = ()


class Operation(StrEnum):
    QUERY = auto()
    CREATE = auto()
    REPLACE = auto()
    PATCH = auto()
    DELETE = auto()
    COMMAND = auto()


class OperationBinding(Binding):
    def __init__(self, value: Operation) -> None:
        self.value = value


def bindings(*sources: object) -> Iterator[Binding]:
    for source in sources:
        while source is not None:
            if isinstance(source, type):
                for base in source.__mro__:
                    yield from vars(base).get(BINDINGS, ())
            else:
                yield from getattr(source, BINDINGS, ())
            source = getattr(source, "__wrapped__", None)


def declare[T](target: T, binding: Binding) -> T:
    current = vars(target).get(BINDINGS, ())
    setattr(target, BINDINGS, (binding, *current))
    return target


def declare_action[**P, R](
    target: Callable[P, Awaitable[R]], binding: Binding
) -> Callable[P, Awaitable[R]]:
    """Attach interface metadata to an async action."""
    if iscoroutinefunction(target):
        target = import_module("fastsprout.actions.action").action(target)
    return declare(target, binding)


def operation[T](value: Operation) -> Callable[[T], T]:
    """Describe the action independently of any interface."""

    def mark(target: T) -> T:
        return declare(target, OperationBinding(value))

    return mark
