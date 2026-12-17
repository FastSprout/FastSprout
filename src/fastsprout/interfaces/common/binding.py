"""Store interface bindings on action declarations."""

from collections.abc import Callable, Iterator

from fastsprout.core.exceptions import FastSproutError

__all__ = [
    "BINDINGS",
    "Binding",
    "attach_binding",
    "bindings",
    "discard_copied_bindings",
    "local_declarations",
]

BINDINGS = "__interface_bindings__"


class Binding:
    """Base for passive transport metadata."""

    __slots__ = ()


class Declaration:
    __slots__ = ("binding",)

    def __init__(self, binding: Binding) -> None:
        self.binding: Binding = binding


def local_declarations(
    source: object, wrapped: object
) -> Iterator[Declaration]:
    if isinstance(source, type):
        for base in source.__mro__:
            yield from vars(base).get(BINDINGS, ())
        return
    current: tuple[Declaration, ...] = getattr(source, BINDINGS, ())
    inherited: tuple[Declaration, ...] = getattr(wrapped, BINDINGS, ())
    yield from (value for value in current if value not in inherited)


def bindings(*sources: object) -> Iterator[Binding]:
    seen: dict[int, object] = {}
    declared: set[Declaration] = set()
    for source in sources:
        while source is not None and id(source) not in seen:
            seen[id(source)] = source
            wrapped = getattr(source, "__wrapped__", None)
            for declaration in local_declarations(source, wrapped):
                if declaration not in declared:
                    declared.add(declaration)
                    yield declaration.binding
            source = wrapped


def attach_binding[T](target: T, binding: Binding) -> T:
    if not isinstance(target, (Callable, classmethod)):
        raise FastSproutError(
            f"Expected a callable action, got {type(target).__name__}"
        )
    try:
        current = vars(target).get(BINDINGS, ())
        setattr(target, BINDINGS, (Declaration(binding), *current))
    except (AttributeError, TypeError) as error:
        raise FastSproutError(
            f"Cannot declare an interface on {type(target).__name__}"
        ) from error
    return target


def discard_copied_bindings(source: object, prepared: object) -> None:
    copied = vars(source).get(BINDINGS)
    if prepared is not source and copied is not None:
        if vars(prepared).get(BINDINGS) is copied:
            vars(prepared).pop(BINDINGS)
