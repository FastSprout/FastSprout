"""Metadata attached to native actions without importing a transport."""

from collections.abc import Callable, Iterator
from enum import StrEnum, auto

__all__ = [
    "BINDINGS",
    "Binding",
    "Operation",
    "OperationBinding",
    "bindings",
    "declare",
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


def operation[T](value: Operation) -> Callable[[T], T]:
    """Describe the action independently of any interface."""

    def mark(target: T) -> T:
        return declare(target, OperationBinding(value))

    return mark
