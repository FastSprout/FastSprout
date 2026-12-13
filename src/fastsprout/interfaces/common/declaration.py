"""Metadata attached to native actions without importing a transport."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterator
from enum import StrEnum, auto
from importlib import import_module
from inspect import isasyncgenfunction, iscoroutinefunction, isgeneratorfunction
from typing import NamedTuple, overload

from fastsprout.core.depends.method import async_generator_method, sync_method

from .implementation.method_annotations import (
    group_members,
    is_function_action,
    is_sync_function,
)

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
    "discard_copied_bindings",
    "operation",
    "prepare_class_method",
    "prepare_static_method",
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


def prepare_generator(
    target: Callable[..., object], *, owner: type[object] | None = None
) -> object:
    invocation = import_module("fastsprout.core.depends.invocation")
    receiver = True if owner is not None else None
    if isasyncgenfunction(target):
        if import_module(
            "fastsprout.core.depends.stream.action"
        ).is_original_stream(target):
            run = target
        else:
            run = invocation.stream_dependencies(target, receiver=receiver)
        return async_generator_method(run, owner) if owner is not None else run
    run = invocation.sync_generator_dependencies(target, receiver=receiver)
    discard_copied_bindings(target, run)
    return sync_method(run, owner) if owner is not None else run


def prepare_static_stream(function: Callable[..., object]) -> object:
    actions = import_module("fastsprout.core.depends.stream.action")
    invocation = import_module("fastsprout.core.depends.invocation")
    source = (
        getattr(function, invocation.STREAM_SOURCE)
        if actions.is_original_stream(function)
        and getattr(function, "binding_owner", None) is None
        else function
    )
    action = actions.StaticStreamAction(source)
    if inherited := local_bindings(function, source):
        vars(action)[BINDINGS] = inherited
    return action


def prepare_static_method(member: staticmethod[..., object]) -> object:
    function = member.__func__
    if isasyncgenfunction(function):
        action = prepare_static_stream(function)
    elif is_function_action(function):
        action = import_module(
            "fastsprout.actions.action.function_action"
        ).GroupFunctionAction(
            function.target,
            dependencies=function.dependencies,
            source=function,
        )
    elif iscoroutinefunction(function):
        action = import_module(
            "fastsprout.actions.action.function_action"
        ).GroupFunctionAction(function)
    elif isgeneratorfunction(function) or is_sync_function(function):
        invocation = import_module("fastsprout.core.depends.invocation")
        prepare = (
            invocation.sync_generator_dependencies
            if isgeneratorfunction(function)
            else invocation.sync_dependencies
        )
        prepared = prepare(function, receiver=False)
        discard_copied_bindings(function, prepared)
        action = invocation.SyncFunctionAction(prepared)
    else:
        return member
    vars(action)[BINDINGS] = (
        *vars(member).get(BINDINGS, ()),
        *vars(action).get(BINDINGS, ()),
    )
    return action


def prepare_class_method[Owner, **P, R](
    member: classmethod[Owner, P, R],
) -> object:
    original = member.__func__
    function = original.target if is_function_action(original) else original
    dependencies = original.dependencies if is_function_action(original) else ()
    if isasyncgenfunction(function):
        stream = import_module("fastsprout.core.depends.stream.action")
        invocation = import_module("fastsprout.core.depends.invocation")
        source = (
            getattr(function, invocation.STREAM_SOURCE)
            if stream.is_original_stream(function)
            else function
        )
        action = stream.ClassStreamAction(source)
    elif iscoroutinefunction(function):
        action = import_module(
            "fastsprout.actions.action.function_action"
        ).ClassMethodAction(function, dependencies=dependencies)
    elif isgeneratorfunction(function) or is_sync_function(function):
        action = import_module(
            "fastsprout.interfaces.common.implementation.sync_class"
        ).SyncClassMethodAction(function)
    else:
        return member
    vars(action)[BINDINGS] = (
        *vars(member).get(BINDINGS, ()),
        *local_bindings(original, getattr(action, "__wrapped__", None)),
    )
    return action


def prepare_group_member(member: object, owner: type[object]) -> object:
    if isinstance(member, classmethod | staticmethod):
        return (
            prepare_class_method(member)
            if isinstance(member, classmethod)
            else prepare_static_method(member)
        )
    if iscoroutinefunction(member):
        actions = import_module("fastsprout.actions.action.function_action")
        return actions.MethodAction(member)
    if isasyncgenfunction(member) or isgeneratorfunction(member):
        return prepare_generator(member, owner=owner)
    if is_sync_function(member):
        invocation = import_module("fastsprout.core.depends.invocation")
        prepared = invocation.sync_dependencies(member, receiver=True)
        discard_copied_bindings(member, prepared)
        return sync_method(prepared, owner)
    return member


def prepare_group[T](target: type[T]) -> type[T]:
    actions = import_module("fastsprout.actions.action")
    if issubclass(target, actions.Action):
        return target
    if vars(target).get("__action_group__") is not True:
        target = actions.action(target)
    for name, original in group_members(target):
        prepared = prepare_group_member(original, target)
        if prepared is not original:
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
    """Attach an interface binding to an existing or newly wrapped action."""
    if isinstance(target, type):
        target = prepare_group(target)
    elif iscoroutinefunction(target):
        target = import_module("fastsprout.actions.action").action(target)
    elif isasyncgenfunction(target) or isgeneratorfunction(target):
        target = prepare_generator(target)
    elif is_sync_function(target):
        prepared = import_module(
            "fastsprout.core.depends.invocation"
        ).sync_dependencies(target)
        discard_copied_bindings(target, prepared)
        target = prepared
    return declare(target, binding)


def operation[T](value: Operation) -> Callable[[T], T]:
    """Describe the action independently of any interface."""

    def mark(target: T) -> T:
        return declare(target, OperationBinding(value))

    return mark
