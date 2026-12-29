"""Metadata attached to native actions without importing a transport."""

from __future__ import annotations

from collections.abc import AsyncIterable, Callable, Generator, Iterable
from enum import StrEnum, auto
from inspect import iscoroutinefunction, isgeneratorfunction
from typing import NamedTuple, cast, overload

from fastsprout.actions.action import Action, action
from fastsprout.actions.action.class_action import reject_dataclass_action
from fastsprout.actions.action.function_action import (
    ClassMethodAction,
    GroupFunctionAction,
    MethodAction,
)
from fastsprout.core.action import (
    ActionPayload,
    ActionTarget,
    CallableActionable,
)
from fastsprout.core.depends.invocation import (
    SyncFunctionAction,
    stream_dependencies,
    sync_dependencies,
    sync_generator_dependencies,
)
from fastsprout.core.depends.method import async_generator_method, sync_method
from fastsprout.core.depends.stream import is_async_stream
from fastsprout.core.depends.stream.action import (
    ClassStreamAction,
    StaticStreamAction,
    is_original_stream,
)
from fastsprout.core.depends.stream.worker import STREAM_SOURCE

from .binding import (
    BINDINGS,
    Binding,
    attach_binding,
    bindings,
    discard_copied_bindings,
    local_declarations,
)
from .implementation.method_annotations import (
    group_members,
    is_function_action,
    is_sync_function,
)
from .implementation.sync_class import SyncClassMethodAction

__all__ = [
    "BINDINGS",
    "ActionGroup",
    "Binding",
    "BoundAction",
    "GroupActionBinding",
    "Operation",
    "OperationBinding",
    "OperationDeclaration",
    "attach_binding",
    "bindings",
    "declare",
    "declare_action",
    "discard_copied_bindings",
    "operation",
    "prepare_action",
    "prepare_class_method",
    "prepare_static_method",
    "prepare_static_stream",
]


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

    action: CallableActionable[..., object]
    name: str
    groups: tuple[ActionGroup, ...]
    bindings: tuple[Binding, ...]
    group_bindings: tuple[Binding, ...] = ()
    read_module_major: Callable[[], int | None] | None = None
    module_name: str = ""
    module_key: str | type[object] | None = None


class GroupActionBinding(Binding):
    """Build actions from an activated group and its declared hierarchy."""

    def __init__(
        self,
        bind: Callable[
            [object, tuple[ActionGroup, ...]], Iterable[BoundAction]
        ],
    ) -> None:
        self.bind = bind


@overload
def declare[T](target: type[T], binding: Binding) -> type[T]: ...


@overload
def declare[I: ActionPayload](
    target: ActionTarget[I], binding: Binding
) -> ActionTarget[I]: ...


def declare(target: object, binding: Binding) -> object:
    return attach_binding(target, binding)


def prepare_generator(
    target: Callable[..., object], *, owner: type[object] | None = None
) -> object:
    receiver = True if owner is not None else None
    if is_async_stream(target):
        run = target
        if not is_original_stream(target):
            run = stream_dependencies(target, receiver=receiver)
        return async_generator_method(run, owner) if owner is not None else run
    sync_run = sync_generator_dependencies(
        cast(Callable[..., Generator[object, None, object]], target),
        receiver=receiver,
    )
    discard_copied_bindings(target, sync_run)
    return sync_method(sync_run, owner) if owner is not None else sync_run


def prepare_static_stream(function: Callable[..., object]) -> object:
    source = (
        getattr(function, STREAM_SOURCE)
        if is_original_stream(function)
        and getattr(function, "binding_owner", None) is None
        else function
    )
    action = StaticStreamAction(
        cast(Callable[..., AsyncIterable[object]], source)
    )
    if inherited := tuple(local_declarations(function, source)):
        vars(action)[BINDINGS] = inherited
    return action


def prepare_static_method(member: staticmethod[..., object]) -> object:
    function = member.__func__
    if is_async_stream(function):
        action = prepare_static_stream(function)
    elif is_function_action(function):
        action = GroupFunctionAction(
            function.target,
            dependencies=function.dependencies,
            source=function,
        )
    elif iscoroutinefunction(function):
        action = GroupFunctionAction(function)
    elif isgeneratorfunction(function) or is_sync_function(function):
        prepared = (
            sync_generator_dependencies(function, receiver=False)
            if isgeneratorfunction(function)
            else sync_dependencies(function, receiver=False)
        )
        discard_copied_bindings(function, prepared)
        action = SyncFunctionAction(prepared)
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
    action: ClassStreamAction | ClassMethodAction | SyncClassMethodAction
    if is_async_stream(function):
        source = (
            getattr(function, STREAM_SOURCE)
            if is_original_stream(function)
            else function
        )
        action = ClassStreamAction(source)
    elif iscoroutinefunction(function):
        action = ClassMethodAction(function, dependencies=dependencies)
    elif isgeneratorfunction(function) or is_sync_function(function):
        action = SyncClassMethodAction(function)
    else:
        return member
    vars(action)[BINDINGS] = (
        *vars(member).get(BINDINGS, ()),
        *local_declarations(original, getattr(action, "__wrapped__", None)),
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
        return MethodAction(member)
    if is_async_stream(member) or isgeneratorfunction(member):
        return prepare_generator(member, owner=owner)
    if is_sync_function(member):
        prepared = sync_dependencies(member, receiver=True)
        discard_copied_bindings(member, prepared)
        return sync_method(prepared, owner)
    return member


def prepare_group[T](target: type[T]) -> type[T]:
    reject_dataclass_action(target)
    if issubclass(target, Action):
        return target
    if vars(target).get("__action_group__") is not True:
        target = action(target)
    for name, original in group_members(target):
        prepared = prepare_group_member(original, target)
        if prepared is not original:
            setattr(target, name, prepared)
    return target


@overload
def declare_action[T](target: type[T], binding: Binding) -> type[T]: ...


@overload
def declare_action[I: ActionPayload](
    target: ActionTarget[I], binding: Binding
) -> ActionTarget[I]: ...


def declare_action(target: object, binding: Binding) -> object:
    return prepare_action(target, binding)


def prepare_action(target: object, binding: Binding) -> object:
    """Attach an interface binding to an existing or newly wrapped action."""
    if isinstance(target, type):
        target = prepare_group(target)
    elif iscoroutinefunction(target):
        target = action(target)
    elif is_async_stream(target) or isgeneratorfunction(target):
        target = prepare_generator(target)
    elif is_sync_function(target):
        prepared = sync_dependencies(target)
        discard_copied_bindings(target, prepared)
        target = prepared
    return attach_binding(target, binding)


class OperationDeclaration:
    def __init__(self, value: Operation) -> None:
        self.binding: OperationBinding = OperationBinding(value)

    @overload
    def __call__[T](self, target: type[T], /) -> type[T]: ...

    @overload
    def __call__[I: ActionPayload](
        self, target: ActionTarget[I], /
    ) -> ActionTarget[I]: ...

    def __call__(self, target: object, /) -> object:
        return attach_binding(target, self.binding)


def operation(value: Operation) -> OperationDeclaration:
    """Describe an action independently of any interface."""
    return OperationDeclaration(value)
