"""Discover interface declarations owned by a Python module."""

from collections.abc import Iterator
from functools import cache
from importlib import import_module
from inspect import isasyncgenfunction
from pathlib import Path
from types import ModuleType

from fastsprout.actions.action import FunctionAction
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.action import CallableActionable
from fastsprout.core.depends import DependsClass
from fastsprout.core.depends.invocation import (
    SyncFunctionAction,
    is_sync_action,
)
from fastsprout.core.depends.providers import (
    ModuleProvider,
    bind_group_provider,
)
from fastsprout.core.depends.stream.action import (
    StaticStreamAction,
    is_original_stream,
)
from fastsprout.core.depends.stream.worker import STREAM_SOURCE
from fastsprout.interfaces.common import BoundAction
from fastsprout.interfaces.common.implementation.callable import (
    original_function,
)

from .exposure import action_bindings, actions, is_declared_action, module_major
from .ownership import bind_public_member

__all__ = ["namespace_actions"]


def namespace_function(member: object, owner: ModuleType) -> BoundAction | None:
    if not is_declared_action(member):
        return None
    source = original_function(getattr(member, STREAM_SOURCE, member))
    if source is None or source.__module__ != owner.__name__:
        return None
    metadata = tuple(action_bindings(member))
    return BoundAction(
        bind_namespace_function(member, owner), source.__name__, (), metadata
    )


def bind_namespace_function(
    member: CallableActionable[..., object], owner: ModuleType
) -> CallableActionable[..., object]:
    if isinstance(member, FunctionAction):
        return member.bind_owner(owner)
    if is_original_stream(member) and isasyncgenfunction(
        stream := getattr(member, STREAM_SOURCE, None)
    ):
        return StaticStreamAction(stream).__get__(owner, type(owner))
    if is_sync_action(member):
        return SyncFunctionAction(member).__get__(owner, type(owner))
    return member


async def namespace_group(
    member: type,
    name: str,
    injector: DependencyInjector,
    provider: ModuleProvider,
) -> Iterator[BoundAction]:
    if member.__module__ != name or not getattr(
        member, "__action_group__", False
    ):
        return iter(())
    group = await injector.aresolve(DependsClass(member), member)
    if not isinstance(group, member):
        raise FastSproutError(
            f"Module provider for {member.__qualname__} returned "
            f"{type(group).__qualname__}"
        )
    bind_public_member(group, provider, member.__qualname__)
    return actions(group)


def namespace_module_name(namespace: ModuleType) -> str:
    name = namespace.__name__
    if name == "__main__":
        if namespace.__spec__ is not None:
            name = namespace.__spec__.name.removesuffix(".__main__")
        elif filename := getattr(namespace, "__file__", None):
            name = Path(filename).stem
    return name.rsplit(".", 1)[-1]


async def namespace_actions(
    name: str, injector: DependencyInjector, provider: ModuleProvider
) -> tuple[BoundAction, ...]:
    # The module name is supplied by the registered namespace.
    # pylint: disable-next=lazy-import
    namespace = import_module(name)
    owner = ModuleType(name)
    bind_group_provider(owner, provider, name)
    found: list[BoundAction] = []
    declarations = {id(value): value for value in vars(namespace).values()}
    for member in declarations.values():
        if isinstance(member, type):
            found.extend(
                await namespace_group(member, name, injector, provider)
            )
        elif (action := namespace_function(member, owner)) is not None:
            found.append(action)

    @cache
    def major() -> int | None:
        return module_major(namespace, None)

    module_name = namespace_module_name(namespace)
    return tuple(
        action._replace(read_module_major=major, module_name=module_name)
        for action in found
    )
