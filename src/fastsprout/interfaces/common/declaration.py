"""Metadata attached to native actions without importing a transport."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterator
from enum import StrEnum, auto
from importlib import import_module
from inspect import (
    isasyncgenfunction,
    iscoroutinefunction,
    isfunction,
    isgeneratorfunction,
)
from typing import TYPE_CHECKING, NamedTuple, TypeGuard, overload

from fastsprout.core.depends.method import async_generator_method, sync_method

from .implementation.method_annotations import group_members

if TYPE_CHECKING:
    from fastsprout.actions.action import FunctionAction

__all__ = [
    "BINDINGS",
    "ActionGroup",
    "Binding",
    "BoundAction",
    "Operation",
    "OperationBinding",
    "bindings",
    "declare",
    "declare_action",
    "operation",
    "prepare_static_stream",
]

BINDINGS = "__interface_bindings__"
COPIED_BINDINGS = "__interface_copied_bindings__"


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


class ActionGroup(NamedTuple):
    name: str
    members: int
    identity: int
    crud: bool = False


class BoundAction(NamedTuple):
    """The native callable and metadata visible to a transport."""

    action: Callable[..., object]
    name: str
    groups: tuple[ActionGroup, ...]
    bindings: tuple[Binding, ...]
    group_bindings: tuple[Binding, ...] = ()
    read_module_major: Callable[[], int | None] | None = None


def local_bindings(source: object, wrapped: object) -> tuple[Binding, ...]:
    if source is wrapped:
        return ()
    current = getattr(source, BINDINGS, ())
    saved = getattr(source, COPIED_BINDINGS, None)
    if saved is not None and saved[0] == id(source):
        return current[: -saved[1]] if saved[1] else current
    inherited = getattr(wrapped, BINDINGS, ())
    copied = 0
    for value, original in zip(
        reversed(current), reversed(inherited), strict=False
    ):
        if value is not original:
            break
        copied += 1
    return current[:-copied] if copied else current


def bindings(*sources: object) -> Iterator[Binding]:
    seen: dict[int, object] = {}
    for source in sources:
        while source is not None and id(source) not in seen:
            seen[id(source)] = source
            wrapped = getattr(source, "__wrapped__", None)
            if isinstance(source, type):
                for base in source.__mro__:
                    yield from vars(base).get(BINDINGS, ())
            else:
                yield from local_bindings(source, wrapped)
            source = wrapped


def declare[T](target: T, binding: Binding) -> T:
    current = vars(target).get(BINDINGS, ())
    wrapped = getattr(target, "__wrapped__", None)
    saved = vars(target).get(COPIED_BINDINGS)
    if saved is None or saved[0] != id(target):
        copied = len(current) - len(local_bindings(target, wrapped))
        setattr(target, COPIED_BINDINGS, (id(target), copied))
    setattr(target, BINDINGS, (binding, *current))
    return target


def discard_copied_bindings(source: object, prepared: object) -> None:
    copied = vars(source).get(BINDINGS)
    if prepared is not source and copied is not None:
        if vars(prepared).get(BINDINGS) is copied:
            vars(prepared).pop(BINDINGS)


def prepare_static_stream(function: Callable[..., object]) -> object:
    invocation = import_module("fastsprout.core.depends.invocation")
    stream = import_module("fastsprout.core.depends.stream.action")
    source = (
        getattr(function, invocation.STREAM_SOURCE)
        if stream.is_original_stream(function)
        and getattr(function, "binding_owner", None) is None
        else function
    )
    result = stream.StaticStreamAction(source)
    if inherited := local_bindings(function, source):
        vars(result)[BINDINGS] = inherited
    return result


def prepare_async_group_method(
    member: object, function: Callable[..., object], owner: type[object]
) -> object:
    if isinstance(member, staticmethod):
        prepared = prepare_static_async(function)
        vars(prepared)[BINDINGS] = vars(member).get(BINDINGS, ())
        return prepared
    if not isasyncgenfunction(function):
        actions = import_module("fastsprout.actions.action.function_action")
        return actions.MethodAction(function)
    invocation = import_module("fastsprout.core.depends.invocation")
    stream = import_module("fastsprout.core.depends.stream.action")
    if stream.is_original_stream(function):
        return async_generator_method(function, owner)
    prepared = invocation.stream_dependencies(function, receiver=True)
    return async_generator_method(prepared, owner)


def prepare_static_async(function: Callable[..., object]) -> object:
    if isasyncgenfunction(function):
        stream = import_module("fastsprout.core.depends.stream.action")
        return stream.StaticStreamAction(function)
    actions = import_module("fastsprout.actions.action.function_action")
    return actions.GroupFunctionAction(function)


def prepare_class_stream(function: Callable[..., object]) -> object:
    invocation = import_module("fastsprout.core.depends.invocation")
    stream = import_module("fastsprout.core.depends.stream.action")
    source = (
        getattr(function, invocation.STREAM_SOURCE)
        if getattr(function, invocation.STREAM_WRAPPER, None) is function
        else function
    )
    return stream.ClassStreamAction(source)


def is_function_action(value: object) -> TypeGuard[FunctionAction[..., object]]:
    actions = import_module("fastsprout.actions.action")
    return isinstance(value, actions.FunctionAction)


def prepare_class_method[Owner, **P, R](
    member: classmethod[Owner, P, R],
) -> object:
    original: object = member.__func__
    actions = import_module("fastsprout.actions.action.function_action")
    function = original.target if is_function_action(original) else original
    dependencies = original.dependencies if is_function_action(original) else ()
    if iscoroutinefunction(function):
        prepared = actions.ClassMethodAction(
            function, dependencies=dependencies
        )
    elif isasyncgenfunction(function):
        prepared = prepare_class_stream(function)
    elif isfunction(function):
        implementation = import_module(
            "fastsprout.interfaces.common.implementation.sync_class"
        )
        prepared = implementation.SyncClassMethodAction(function)
    else:
        return member
    vars(prepared)[BINDINGS] = (
        *vars(member).get(BINDINGS, ()),
        *local_bindings(original, getattr(prepared, "__wrapped__", None)),
    )
    return prepared


def prepare_group_member(member: object, owner: type[object]) -> object:
    static = isinstance(member, staticmethod)
    function = member.__func__ if static else member
    if iscoroutinefunction(function) or isasyncgenfunction(function):
        return prepare_async_group_method(member, function, owner)
    if not isfunction(function):
        return member
    invocation = import_module("fastsprout.core.depends.invocation")
    prepared = (
        invocation.sync_generator_dependencies(function, receiver=not static)
        if isgeneratorfunction(function)
        else invocation.sync_dependencies(function, receiver=not static)
    )
    discard_copied_bindings(function, prepared)
    if not static:
        return sync_method(prepared, owner)
    prepared = invocation.SyncFunctionAction(prepared)
    if inherited := vars(member).get(BINDINGS, ()):
        vars(prepared)[BINDINGS] = inherited
    return prepared


def prepare_group[T](target: type[T]) -> type[T]:
    actions = import_module("fastsprout.actions.action")
    if issubclass(target, actions.Action):
        return target
    if vars(target).get("__action_group__") is not True:
        target = actions.action(target)
    for name, member in group_members(target):
        prepared = (
            prepare_class_method(member)
            if isinstance(member, classmethod)
            else prepare_group_member(member, target)
        )
        if prepared is not member:
            setattr(target, name, prepared)
    return target


@overload
def declare_action[T](target: type[T], binding: Binding) -> type[T]: ...


@overload
def declare_action[**P, R](
    target: Callable[P, Awaitable[R]], binding: Binding
) -> Callable[P, Awaitable[R]]: ...


@overload
def declare_action[TargetT](target: TargetT, binding: Binding) -> TargetT: ...


def declare_action(target: object, binding: Binding) -> object:
    """Attach interface metadata to an action or group."""
    if isinstance(target, type):
        target = prepare_group(target)
    elif iscoroutinefunction(target):
        target = import_module("fastsprout.actions.action").action(target)
    elif isasyncgenfunction(target):
        invocation = import_module("fastsprout.core.depends.invocation")
        stream = import_module("fastsprout.core.depends.stream.action")
        target = (
            target
            if stream.is_original_stream(target)
            else invocation.stream_dependencies(target)
        )
    elif isfunction(target):
        invocation = import_module("fastsprout.core.depends.invocation")
        prepare = (
            invocation.sync_generator_dependencies
            if isgeneratorfunction(target)
            else invocation.sync_dependencies
        )
        source = target
        target = prepare(source)
        discard_copied_bindings(source, target)
    return declare(target, binding)


def operation[T](value: Operation) -> Callable[[T], T]:
    """Describe the action independently of any interface."""

    def mark(target: T) -> T:
        return declare(target, OperationBinding(value))

    return mark
