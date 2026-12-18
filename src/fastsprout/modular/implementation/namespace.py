"""Discover interface declarations owned by a Python module."""

from collections.abc import Callable, Iterator, Mapping
from functools import cache
from importlib import import_module
from importlib.metadata import Distribution
from inspect import get_annotations, getattr_static, isasyncgenfunction
from itertools import chain
from pathlib import Path
from sys import modules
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
from fastsprout.interfaces.common.binding import BINDINGS
from fastsprout.interfaces.common.implementation.callable import (
    original_function,
)
from fastsprout.interfaces.common.protocols.moduleable import (
    NamespaceModuleable,
)

from ..protocols import Facadeable
from .exposure import action_bindings, actions, is_declared_action, module_major
from .ownership import action_sources, bind_public_member, facade_annotations
from .package_discovery import (
    loaded_children,
    module_facades,
    namespace_conflict,
    namespace_distribution,
    owned_namespaces,
    package_namespaces,
)

__all__ = ["facade_namespace_actions", "namespace_actions"]


def namespace_function(
    member: object, owner: ModuleType, omit: frozenset[int]
) -> BoundAction | None:
    if not has_declaration(member) or not is_declared_action(member):
        return None
    source = original_function(getattr(member, STREAM_SOURCE, member))
    if (
        source is None
        or id(source) in omit
        or source.__module__ != owner.__name__
    ):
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
    injector: DependencyInjector,
    provider: ModuleProvider,
) -> Iterator[BoundAction]:
    group = await injector.aresolve(DependsClass(member), member)
    if not isinstance(group, member):
        raise FastSproutError(
            f"Module provider for {member.__qualname__} returned "
            f"{type(group).__qualname__}"
        )
    bind_public_member(group, provider, member.__qualname__)
    return actions(group)


def has_declaration(member: object) -> bool:
    pending = [member, getattr_static(member, "__call__", None)]
    seen: set[int] = set()
    while pending:
        value = pending.pop()
        if value is None or id(value) in seen:
            continue
        seen.add(id(value))
        if getattr_static(value, BINDINGS, ()):
            return True
        pending.append(getattr_static(value, "__wrapped__", None))
    return False


def namespace_member(
    member: object, name: str, owner: ModuleType, omit: frozenset[int]
) -> type | BoundAction | None:
    if id(member) in omit or not callable(member):
        return None
    if isinstance(member, type):
        if member.__module__ == name and getattr(
            member, "__action_group__", False
        ):
            return member
        return None
    return namespace_function(member, owner, omit)


async def bind_namespace_member(
    member: type | BoundAction,
    injector: DependencyInjector,
    provider: ModuleProvider,
    ambiguous: bool,
) -> Iterator[BoundAction]:
    if ambiguous:
        label = member.__qualname__ if isinstance(member, type) else member.name
        raise FastSproutError(f"ambiguous module owner for {label}")
    if isinstance(member, type):
        return await namespace_group(member, injector, provider)
    return iter((member,))


def namespace_module_name(namespace: ModuleType) -> str:
    name = namespace.__name__
    if name == "__main__":
        if namespace.__spec__ is not None:
            name = namespace.__spec__.name.removesuffix(".__main__")
        elif filename := getattr(namespace, "__file__", None):
            name = Path(filename).stem
    return name.rsplit(".", 1)[-1]


async def namespace_actions(
    name: str,
    injector: DependencyInjector,
    provider: ModuleProvider,
    *,
    omit: frozenset[int] = frozenset(),
    ambiguous: bool = False,
    selected_module: NamespaceModuleable | None = None,
    facade_namespaces: frozenset[str] = frozenset(),
) -> tuple[BoundAction, ...]:
    # pylint: disable-next=lazy-import
    namespace = import_module(name)
    found: list[BoundAction] = []
    sources = (
        (namespace, *loaded_children(namespace))
        if selected_module is not None
        else (namespace,)
    )
    conflict = ambiguous or (
        selected_module is not None
        and namespace_conflict(sources, selected_module, facade_namespaces)
    )
    for source in sources:
        owner = ModuleType(source.__name__)
        bind_group_provider(owner, provider, name)
        declarations = {id(value): value for value in vars(source).values()}
        for member in declarations.values():
            selected = namespace_member(member, source.__name__, owner, omit)
            if selected is not None:
                found.extend(
                    await bind_namespace_member(
                        selected, injector, provider, conflict
                    )
                )

    @cache
    def major() -> int | None:
        return module_major(namespace, namespace_distribution(namespace))

    module_name = namespace_module_name(namespace)
    return tuple(
        action._replace(read_module_major=major, module_name=module_name)
        for action in found
    )


def resolved_annotations(
    value: type | Callable[..., object],
) -> Mapping[str, object]:
    try:
        return get_annotations(value, eval_str=True)
    except (NameError, TypeError):
        return facade_annotations(value)


def declared_members(base: type) -> Iterator[object]:
    for value in (*vars(base).values(), *resolved_annotations(base).values()):
        if isinstance(value, property) and value.fget is not None:
            yield from resolved_annotations(value.fget).values()
        yield (
            value.__func__
            if isinstance(value, staticmethod | classmethod)
            else value
        )


def facade_members(facades: set[type[Facadeable]]) -> set[int]:
    omit: set[int] = set()
    pending = list(facades)
    seen: set[type] = set()
    while pending:
        candidate = pending.pop()
        if candidate in seen:
            continue
        seen.add(candidate)
        omit.add(id(candidate))
        for value in chain.from_iterable(
            map(declared_members, candidate.__mro__)
        ):
            if isinstance(value, type) and getattr(
                value, "__action_group__", False
            ):
                pending.append(value)
            sources = tuple(action_sources(value))
            omit.update(map(id, sources))
            omit.update(id(original_function(source)) for source in sources)
    return omit


async def facade_namespace_actions(
    facade: type[Facadeable],
    public: tuple[BoundAction, ...],
    injector: DependencyInjector,
    provider: ModuleProvider,
    distribution: Distribution | None = None,
    peers: tuple[type[Facadeable], ...] = (),
) -> tuple[BoundAction, ...]:
    if "<locals>" in facade.__qualname__:
        return ()
    namespace = modules.get(facade.__module__)
    if namespace is None:
        return ()
    namespaces = package_namespaces(namespace, distribution, facade)
    owners = {item.__name__ for item in namespaces}
    declarations = {
        item: module_facades(item, owners | {facade.__module__})
        for item in namespaces
    }
    facades = set().union(*declarations.values())
    facades.update(item for item in peers if item.__module__ in owners)
    facades.add(facade)
    omit = facade_members(facades)
    omit.update(id(original_function(action.action)) for action in public)
    group_names = {group.name for action in public for group in action.groups}
    omit.update(
        id(value)
        for item in namespaces
        for value in vars(item).values()
        if isinstance(value, type) and value.__name__ in group_names
    )
    discovered = [
        action
        for item, ambiguous in owned_namespaces(declarations, facades, facade)
        for action in await namespace_actions(
            item.__name__,
            injector,
            provider,
            omit=frozenset(omit),
            ambiguous=ambiguous,
        )
    ]

    @cache
    def major() -> int | None:
        return module_major(facade, distribution)

    name = (
        distribution.name
        if distribution is not None
        else facade.__name__.removesuffix("Facade") or facade.__name__
    )
    read_major = public[0].read_module_major if public else major
    return tuple(
        action._replace(read_module_major=read_major, module_name=name)
        for action in discovered
    )
