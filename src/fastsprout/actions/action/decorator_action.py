"""Decorate ordinary async functions and callable action groups."""

import inspect
import sys
from collections.abc import Awaitable, Callable, Mapping, Sequence
from functools import partial
from types import MethodType
from typing import Self, TypeGuard, get_type_hints, overload

from fastsprout.core.depends import DependsClass, inject_depends
from fastsprout.core.depends.invocation import (
    is_dependency_stream,
    stream_dependencies,
)
from fastsprout.core.depends.providers import use_group_provider
from fastsprout.core.depends.stream.action import StaticStreamAction
from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types import AsyncFunctionable, AsyncMethodable
from fastsprout.core.types.schema import Schema

from .class_action import Action
from .function_action import FunctionAction, GroupFunctionAction, MethodAction

read_annotations = inspect.get_annotations
if sys.version_info >= (3, 14):  # pragma: no cover
    from annotationlib import Format, get_annotations

    read_annotations = partial(get_annotations, format=Format.FORWARDREF)

__all__ = ["action", "decorate_action_group"]


class ActionTypeError(FastSproutError, TypeError):
    """An action declaration has an unsupported type."""


class ActionGroupDependency[T]:
    @overload
    def __init__(
        self, marker: DependsClass, annotation: Callable[..., T]
    ) -> None: ...

    @overload
    def __init__(self, marker: DependsClass, annotation: object) -> None: ...

    def __init__(self, marker: DependsClass, annotation: object) -> None:
        self.marker = marker
        self.annotation = annotation

    @overload
    def __get__[Owner](self, instance: None, owner: type[Owner]) -> Self: ...

    @overload
    def __get__[Owner](self, instance: Owner, owner: type[Owner]) -> T: ...

    def __get__[Owner](
        self, instance: Owner | None, owner: type[Owner]
    ) -> Self | T:
        if instance is None:
            return self
        with use_group_provider(instance):
            return inject_depends.resolve(self.marker, self.annotation)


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
        annotations = read_annotations(base)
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


def prepare_static_action(member: staticmethod) -> object:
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
    member: Action[Schema, Schema] | FunctionAction[..., object] | staticmethod,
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
    return action_group


class ActionDecorator:
    def __init__(self, dependencies: Sequence[DependsClass]) -> None:
        self.dependencies = dependencies

    @overload
    def __call__[T](self, target: type[T]) -> type[T]: ...

    @overload
    def __call__[Owner, **P, R](
        self, target: AsyncMethodable[Owner, P, R]
    ) -> MethodAction[Owner, P, R]: ...

    @overload
    def __call__[**P, R](
        self, target: AsyncFunctionable[P, R]
    ) -> FunctionAction[P, R]: ...

    def __call__[T, Owner, **P, R](
        self,
        target: type[T]
        | AsyncMethodable[Owner, P, R]
        | Callable[P, Awaitable[R]],
    ) -> type[T] | Callable[P, Awaitable[R]] | MethodAction[Owner, P, R]:
        if isinstance(target, staticmethod):
            result = staticmethod(self.function(target.__func__))
            vars(result).update(vars(target))
            return result
        if isinstance(target, type):
            if self.dependencies:
                type.__setattr__(target, "dependencies", self.dependencies)
            return decorate_action_group(target)
        return self.function(target)

    def function[Owner, **P, R](
        self,
        target: AsyncMethodable[Owner, P, R] | Callable[P, Awaitable[R]],
    ) -> MethodAction[Owner, P, R] | FunctionAction[P, R]:
        def is_method(
            candidate: AsyncMethodable[Owner, P, R] | Callable[P, Awaitable[R]],
        ) -> TypeGuard[AsyncMethodable[Owner, P, R]]:
            return (
                inspect.iscoroutinefunction(candidate)
                and next(iter(inspect.signature(candidate).parameters), None)
                == "self"
            )

        if is_method(target):
            return MethodAction(target, dependencies=self.dependencies)
        if not inspect.iscoroutinefunction(target):
            raise ActionTypeError("@action requires an async function or class")
        return FunctionAction(target, dependencies=self.dependencies)


@overload
def action(*, dependencies: Sequence[DependsClass] = ()) -> ActionDecorator: ...


@overload
def action[T](
    target: type[T], *, dependencies: Sequence[DependsClass] = ()
) -> type[T]: ...


@overload
def action[Owner, **P, R](
    target: AsyncMethodable[Owner, P, R],
    *,
    dependencies: Sequence[DependsClass] = (),
) -> MethodAction[Owner, P, R]: ...


@overload
def action[**P, R](
    target: AsyncFunctionable[P, R],
    *,
    dependencies: Sequence[DependsClass] = (),
) -> FunctionAction[P, R]: ...


def action[T, Owner, **P, R](
    target: type[T]
    | AsyncMethodable[Owner, P, R]
    | Callable[P, Awaitable[R]]
    | None = None,
    *,
    dependencies: Sequence[DependsClass] = (),
) -> (
    type[T]
    | Callable[P, Awaitable[R]]
    | MethodAction[Owner, P, R]
    | ActionDecorator
):
    """Make a function or action_group participate in direct-call dependency injection."""
    decorator = ActionDecorator(dependencies)
    return decorator if target is None else decorator(target)
