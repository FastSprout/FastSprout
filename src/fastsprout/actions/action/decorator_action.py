"""Decorate ordinary async functions and callable action groups."""

from __future__ import annotations

import inspect
import sys
from collections.abc import (
    Awaitable,
    Callable,
    Coroutine,
    Iterable,
    Mapping,
    Sequence,
)
from functools import partial
from types import MethodType, new_class
from typing import get_type_hints, overload

from fastsprout.core.action import FunctionActionable, MethodActionable
from fastsprout.core.depends import DependsClass
from fastsprout.core.depends.invocation import (
    is_dependency_stream,
    stream_dependencies,
)
from fastsprout.core.depends.signature import first_parameter
from fastsprout.core.depends.stream.action import StaticStreamAction
from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.schema import Schema

from .class_action import Action, reject_dataclass_action
from .function_action import FunctionAction, GroupFunctionAction, MethodAction
from .group_dependency import ActionGroupDependency, group_dependency_fields

read_hints: Callable[[type], Mapping[str, object]] = inspect.get_annotations
if sys.version_info >= (3, 14):  # pragma: no cover
    # annotationlib is available starting with Python 3.14.
    # pylint: disable-next=local-import
    from annotationlib import Format, get_annotations

    read_hints = partial(get_annotations, format=Format.FORWARDREF)

__all__ = ["ActionGroupDependency", "action", "decorate_action_group"]
__all__.append("group_action")


class ActionTypeError(FastSproutError, TypeError):
    """An action declaration has an unsupported type."""


class ActionGroupBase:
    __slots__ = ()

    def __init_subclass__(cls, **kwargs: object) -> None:
        if cls.__bases__[0] is not ActionGroupBase:
            super().__init_subclass__(**kwargs)


def weak_group[T](group: type[T]) -> type[T]:
    if group.__weakrefoffset__:
        return group
    if group.__itemsize__:
        raise ActionTypeError(f"Cannot add weakrefs to {group.__qualname__}")
    return new_class(
        group.__name__,
        (ActionGroupBase, group),
        exec_body=lambda namespace: namespace.update(
            __slots__=("__weakref__",),
            __module__=group.__module__,
            __qualname__=group.__qualname__,
            __doc__=group.__doc__,
            __action_group__=True,
        ),
    )


def group_action[I: Schema, O: Schema, **P, R](
    member: Action[I, O] | FunctionAction[P, R],
) -> Callable[[I], Awaitable[O]] | FunctionAction[P, R]:
    if isinstance(member, MethodAction):
        return member
    if isinstance(member, FunctionAction):
        return GroupFunctionAction(
            member.target,
            dependencies=member.dependencies,
            source=member
            if member.binding_owner is not None
            else member.__wrapped__,
        )
    function = inspect.unwrap(member.__call__, stop=inspect.isfunction)
    return GroupFunctionAction(
        MethodType(function, member),
        dependencies=member.dependencies,
        source=member,
    )


def resolve_dependency_annotations(
    base: type[object], selected: Mapping[str, object]
) -> dict[str, object]:
    holder = type(
        "DependencyAnnotations",
        (),
        {
            "__annotations__": dict(selected),
            "__type_params__": base.__type_params__,
        },
    )
    try:
        module = sys.modules.get(base.__module__)
        return get_type_hints(
            holder,
            globalns={} if module is None else vars(module),
            localns=dict(vars(base)),
        )
    except NameError as error:
        raise FastSproutError(
            f"Cannot resolve dependency annotations for "
            f"{base.__module__}.{base.__qualname__}: {error}"
        ) from error


def dependency_annotations(
    action_group: type[object], names: set[str]
) -> dict[str, object]:
    result: dict[str, object] = {}
    for base in action_group.__mro__:
        if not names:
            break
        annotations = read_hints(base)
        selected = {
            name: annotations[name] for name in names & annotations.keys()
        }
        result.update(resolve_dependency_annotations(base, selected))
        names -= selected.keys()
    if names:
        raise FastSproutError(
            f"Missing dependency annotations on {action_group.__qualname__}: "
            f"{', '.join(sorted(names))}"
        )
    return result


def decorate_group_stream(
    group: type[object], name: str, member: object
) -> None:
    if name.startswith("_") or not inspect.isasyncgenfunction(member):
        return
    if not is_dependency_stream(member):
        setattr(group, name, stream_dependencies(member, receiver=True))


def prepare_static_action(member: staticmethod[..., object]) -> object:
    function = member.__func__
    result: object
    if isinstance(function, Action | FunctionAction):
        result = group_action(function)
    elif inspect.isasyncgenfunction(function):
        result = StaticStreamAction(function)
    elif inspect.iscoroutinefunction(function):
        result = GroupFunctionAction(function)
    else:
        return member
    vars(result)["__wrapped__"] = member
    return result


def prepare_group_action(
    member: Action[Schema, Schema]
    | FunctionAction[..., object]
    | staticmethod[..., object],
    owner: type[object],
) -> object:
    if isinstance(member, staticmethod):
        return prepare_static_action(member)
    if (
        isinstance(member, FunctionAction)
        and not isinstance(member, MethodAction)
        and inspect.isfunction(member.target)
    ):
        function = member.target
        if (
            function.__qualname__.rpartition(".")[0] == owner.__qualname__
            and function.__module__ == owner.__module__
        ):
            method = MethodAction(function, dependencies=member.dependencies)
            vars(method)["__wrapped__"] = member
            return method
    return group_action(member)


def decorate_action_group[T](action_group: type[T]) -> type[T]:
    reject_dataclass_action(action_group)
    type.__setattr__(action_group, "__action_group__", True)
    names = {
        name
        for name, member in vars(action_group).items()
        if isinstance(member, DependsClass) and member.dependency is None
    }
    annotations = dependency_annotations(action_group, names)
    for name, member in vars(action_group).items():
        if isinstance(member, Action | FunctionAction | staticmethod):
            setattr(
                action_group, name, prepare_group_action(member, action_group)
            )
            continue
        if isinstance(member, DependsClass):
            setattr(
                action_group,
                name,
                ActionGroupDependency(member, annotations.get(name, object)),
            )
            continue
        if name.startswith("_") or not inspect.iscoroutinefunction(member):
            decorate_group_stream(action_group, name, member)
            continue
        setattr(action_group, name, MethodAction(member))
    fields = group_dependency_fields(action_group)
    type.__setattr__(action_group, "__fastsprout_field_dependencies__", fields)
    return weak_group(action_group)


class ActionDecorator:
    """Add dependency injection to an action or action group."""

    def __init__(self, dependencies: Sequence[DependsClass] = ()) -> None:
        self.dependencies = dependencies

    @overload
    def __call__(
        self, *, dependencies: Sequence[DependsClass] = ()
    ) -> ActionDecorator: ...

    @overload
    def __call__[T](
        self, target: type[T], *, dependencies: Sequence[DependsClass] = ()
    ) -> type[T]: ...

    @overload
    def __call__[R: Schema | Iterable[Schema] | None](
        self,
        target: FunctionActionable[[], Coroutine[object, object, R]],
        *,
        dependencies: Sequence[DependsClass] = (),
    ) -> FunctionAction[[], R]: ...

    @overload
    def __call__[I: Schema, R: Schema | Iterable[Schema] | None](
        self,
        target: FunctionActionable[[I], Coroutine[object, object, R]],
        *,
        dependencies: Sequence[DependsClass] = (),
    ) -> FunctionAction[[I], R]: ...

    @overload
    def __call__[Owner, R: Schema | Iterable[Schema] | None](
        self,
        target: MethodActionable[Owner, [], Coroutine[object, object, R]],
        *,
        dependencies: Sequence[DependsClass] = (),
    ) -> MethodAction[Owner, [], R]: ...

    @overload
    def __call__[Owner, I: Schema, R: Schema | Iterable[Schema] | None](
        self,
        target: FunctionActionable[[Owner, I], Coroutine[object, object, R]],
        *,
        dependencies: Sequence[DependsClass] = (),
    ) -> MethodAction[Owner, [I], R]: ...

    def __call__(
        self,
        target: object = None,
        *,
        dependencies: Sequence[DependsClass] = (),
    ) -> object:
        if target is None:
            return ActionDecorator(dependencies)
        decorator = ActionDecorator(dependencies) if dependencies else self
        return decorator.decorate(target)

    def decorate(self, target: object) -> object:
        if isinstance(target, staticmethod):
            result = staticmethod(self.function(target.__func__))
            vars(result).update(vars(target))
            return result
        if isinstance(target, type):
            if self.dependencies:
                type.__setattr__(target, "dependencies", self.dependencies)
            return decorate_action_group(target)
        return self.function(target)

    def function(self, target: object) -> Callable[..., Awaitable[object]]:
        if not inspect.iscoroutinefunction(target):
            raise ActionTypeError("@action requires an async function or class")
        if first_parameter(target) == "self":
            return MethodAction(target, dependencies=self.dependencies)
        return FunctionAction(target, dependencies=self.dependencies)


action: ActionDecorator = ActionDecorator()
