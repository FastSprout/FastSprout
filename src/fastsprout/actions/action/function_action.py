"""Typed actions and the direct-call execution wrapper."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from copy import copy
from inspect import Signature, isfunction, signature
from types import MethodType
from typing import Concatenate, cast
from weakref import WeakValueDictionary

from fastsprout.core.depends import DependsClass, inject_depends
from fastsprout.core.depends.invocation import (
    DependencyOwnable,
    with_dependencies,
)
from fastsprout.core.depends.method import method_receiver
from fastsprout.core.depends.providers import (
    check_group_owner,
    group_provider,
    has_group_provider,
    use_group_provider,
)

__all__ = [
    "ClassMethodAction",
    "FunctionAction",
    "GroupFunctionAction",
    "MethodAction",
]


class FunctionAction[**P, R]:
    """Callable action that leaves separately assigned functions unbound."""

    __fastsprout_has_receiver__ = False

    def __init__(
        self,
        function: Callable[P, Awaitable[R]],
        *,
        dependencies: Sequence[DependsClass] = (),
        source: Callable[P, Awaitable[R]] | None = None,
    ) -> None:
        self.dependencies: Sequence[DependsClass] = dependencies
        self.target: Callable[P, Awaitable[R]] = function
        self.bound_owner: object | None = None
        self.owner_bindings: (
            WeakValueDictionary[int, FunctionAction[P, R]] | None
        ) = None
        self.function: Callable[P, Awaitable[R]] = with_dependencies(
            function, dependencies, method=self.__fastsprout_has_receiver__
        )
        self.__wrapped__: Callable[P, Awaitable[R]] = (
            function if source is None else source
        )

    def __depends_receiver__(self) -> bool:
        return (
            isinstance(self.target, MethodProvider)
            and self.target.receiver() is not None
        )

    def __set_name__(self, owner: type[object], name: str) -> None:
        function = self.target
        if (
            type(self) is FunctionAction
            and isfunction(function)
            and function.__qualname__.rpartition(".")[0] == owner.__qualname__
            and function.__module__ == owner.__module__
        ):
            method = MethodAction(function, dependencies=self.dependencies)
            vars(method)["__wrapped__"] = self
            type.__setattr__(owner, name, method)

    @property
    def binding_owner(self) -> object | None:
        source = self.__wrapped__
        if isinstance(source, staticmethod):
            source = source.__func__
        receiver = self.bound_owner
        if isinstance(source, FunctionAction) and has_group_provider(
            owner := source.binding_owner
        ):
            if (
                receiver is not owner
                and (provider := group_provider(receiver)) is not None
            ):
                check_group_owner(owner, provider, type(receiver).__qualname__)
            return owner
        return receiver

    async def __call__(self, /, *args: P.args, **kwargs: P.kwargs) -> R:
        if (
            isinstance(self.target, MethodProvider)
            and args
            and isinstance(args[0], self.target.owner)
        ):
            with use_group_provider(args[0]):
                return await self.target.function(args[0], *args[1:], **kwargs)
        if isinstance(self.target, MethodProvider):
            owner = kwargs.get(self.target.receiver_name)
            if isinstance(owner, self.target.owner):
                remaining = dict(kwargs)
                del remaining[self.target.receiver_name]
                with use_group_provider(owner):
                    return await self.target.function(owner, **remaining)
        with use_group_provider(self.binding_owner):
            return await self.function(*args, **kwargs)

    def bind_owner(self, owner: object) -> FunctionAction[P, R]:
        if self.bound_owner is not None:
            return self
        if self.owner_bindings is None:
            self.owner_bindings = WeakValueDictionary()
        key = id(owner)
        bound = self.owner_bindings.get(key)
        if bound is None:
            bound = copy(self)
            bound.bound_owner = owner
            bound.owner_bindings = None
            self.owner_bindings[key] = bound
        return bound

    @property
    def dependency(self) -> DependsClass:
        return DependsClass(self)


class GroupFunctionAction[**P, R](FunctionAction[P, R]):
    def __init__(
        self,
        function: Callable[P, Awaitable[R]],
        *,
        dependencies: Sequence[DependsClass] = (),
        source: Callable[P, Awaitable[R]] | None = None,
    ) -> None:
        super().__init__(function, dependencies=dependencies, source=source)
        self.bindings: WeakValueDictionary[
            tuple[int, ...], FunctionAction[P, R]
        ] = WeakValueDictionary()

    def __get__[Owner](
        self, instance: Owner | None, owner: type[Owner] | None = None
    ) -> FunctionAction[P, R]:
        if instance is not None:
            if (
                not isinstance(instance, DependencyOwnable)
                or not instance.dependencies
            ):
                return self.bind_owner(instance)
            dependencies = (*instance.dependencies, *self.dependencies)
            key = (id(instance), *(id(marker) for marker in dependencies))
            bound = self.bindings.get(key)
            if bound is None:
                bound = FunctionAction(
                    self.target,
                    dependencies=dependencies,
                    source=self.__wrapped__,
                )
                bound.bound_owner = instance
                self.bindings[key] = bound
            return bound
        return self


class ClassMethodAction(GroupFunctionAction[..., object]):
    """Bind the class argument while retaining the module-owning instance."""

    def __init__(
        self,
        function: Callable[..., Awaitable[object]],
        *,
        dependencies: Sequence[DependsClass] = (),
    ) -> None:
        super().__init__(function, dependencies=dependencies)
        self.classes: dict[type[object], GroupFunctionAction[..., object]] = {}

    def __get__(
        self, instance: object | None, owner: type[object] | None = None
    ) -> FunctionAction[..., object]:
        if owner is None:
            owner = type(instance)
        if owner not in self.classes:
            self.classes[owner] = GroupFunctionAction(
                MethodType(self.target, owner), dependencies=self.dependencies
            )
        return self.classes[owner].__get__(instance, owner)


class MethodProvider[Owner, **P, R]:
    def __init__(
        self,
        function: Callable[Concatenate[Owner, P], Awaitable[R]],
        owner: type[Owner],
    ) -> None:
        self.function: Callable[Concatenate[Owner, P], Awaitable[R]] = function
        self.owner: type[Owner] = owner
        self.__name__: str = function.__name__
        self.__wrapped__: Callable[Concatenate[Owner, P], Awaitable[R]] = (
            function
        )
        parameters = signature(function)
        self.receiver_name: str = next(iter(parameters.parameters))
        self.__signature__: Signature = parameters.replace(
            parameters=tuple(parameters.parameters.values())[1:]
        )

    def receiver(self) -> Owner | None:
        return method_receiver(self.owner)

    async def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R:
        instance = self.receiver()
        if instance is None:
            instance = await inject_depends.aresolve(
                DependsClass(self.owner), self.owner
            )
        return await self.function(instance, *args, **kwargs)


class MethodAction[Owner, **P, R](FunctionAction[Concatenate[Owner, P], R]):
    __fastsprout_has_receiver__ = True

    def __init__(
        self,
        function: Callable[Concatenate[Owner, P], Awaitable[R]],
        *,
        dependencies: Sequence[DependsClass] = (),
    ) -> None:
        super().__init__(function, dependencies=dependencies)
        self.providers: dict[type[object], FunctionAction[P, R]] = {}
        self.bindings: WeakValueDictionary[int, FunctionAction[P, R]] = (
            WeakValueDictionary()
        )

    def __get__(
        self, instance: object | None, owner: type[object]
    ) -> FunctionAction[P, R]:
        if instance is not None:
            key = id(instance)
            bound_action = self.bindings.get(key)
            if bound_action is None:
                bound: Callable[P, Awaitable[R]] = MethodType(
                    self.function, instance
                )
                bound_action = FunctionAction(bound)
                # The bound method already resolves its dependencies.
                bound_action.function = bound
                bound_action.bound_owner = instance
                self.bindings[key] = bound_action
            return bound_action
        if owner not in self.providers:
            self.providers[owner] = FunctionAction(
                MethodProvider(self.function, cast(type[Owner], owner))
            )
        return self.providers[owner]
