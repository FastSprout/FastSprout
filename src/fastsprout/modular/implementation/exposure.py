"""Select the native actions exposed through an active public facade."""

from collections.abc import Iterable, Iterator
from functools import cache
from importlib.metadata import Distribution
from inspect import getattr_static, getfile
from pathlib import Path
from tomllib import load
from types import ModuleType
from typing import TypeGuard

from packaging.version import InvalidVersion, Version

from fastsprout.actions.action import Action, FunctionAction
from fastsprout.actions.action.decorator_action import ActionGroupDependency
from fastsprout.actions.action.group_ownership import (
    bind_public_member,
    class_members,
    is_native_group,
)
from fastsprout.actions.service import DataS
from fastsprout.core.action import CallableActionable
from fastsprout.core.depends.invocation import (
    is_dependency_stream,
    is_sync_action,
)
from fastsprout.core.depends.providers import group_provider
from fastsprout.core.depends.stream.action import StaticStreamAction
from fastsprout.core.exceptions import FastSproutError
from fastsprout.interfaces.common import (
    ActionGroup,
    Binding,
    BoundAction,
    bindings,
)
from fastsprout.interfaces.common.declaration import GroupActionBinding

from ..protocols import Facadeable
from .ownership import (
    declared_fields,
    facade_annotations,
    is_invocation_dependency,
    is_typed_property,
)

__all__ = [
    "action_bindings",
    "actions",
    "is_declared_action",
    "module_major",
    "native_members",
    "public_actions",
]


def source_version(facade: type[Facadeable] | ModuleType) -> object:
    project = module_project(facade)
    if project is None:
        return None
    try:
        with project.open("rb") as file:
            return load(file).get("project", {}).get("version")
    except (OSError, ValueError, AttributeError) as error:
        raise FastSproutError(
            f"Invalid module metadata in {project}"
        ) from error


def module_project(facade: type[Facadeable] | ModuleType) -> Path | None:
    projects = {source_project(source) for source in source_roots(facade)}
    if len(projects) > 1:
        raise FastSproutError(f"Ambiguous project for {facade.__name__}")
    return next(iter(projects), None)


def source_roots(facade: type[Facadeable] | ModuleType) -> Iterable[Path]:
    try:
        return (Path(getfile(facade)).resolve().parent,)
    except (OSError, TypeError):
        if not isinstance(facade, ModuleType):
            return ()
        paths = vars(facade).get("__path__")
        if not isinstance(paths, Iterable):
            return ()
        return (Path(path).resolve() for path in paths if isinstance(path, str))


def source_project(source: Path) -> Path | None:
    for parent in (source, *source.parents):
        project = parent / "pyproject.toml"
        if project.is_file():
            return project
    return None


def module_major(
    facade: type[Facadeable] | ModuleType, distribution: Distribution | None
) -> int | None:
    name = (
        facade.__name__
        if isinstance(facade, ModuleType)
        else facade.__qualname__
    )
    try:
        version = (
            source_version(facade)
            if distribution is None
            else distribution.version
        )
        if version is None:
            return None
        if isinstance(version, str):
            return Version(version).major
    except (InvalidVersion, UnicodeDecodeError) as error:
        raise FastSproutError(f"Invalid module version for {name}") from error
    raise FastSproutError(f"Invalid module version for {name}")


def members(owner: object) -> Iterator[tuple[str, object]]:
    names = declared_fields(owner)
    annotations = {
        name: annotation
        for base in reversed(type(owner).__mro__)
        for name, annotation in facade_annotations(base).items()
    }
    names.update(
        dict.fromkeys(
            name
            for name, value in class_members(owner).items()
            if not name.startswith("_")
            and (
                isinstance(value, FunctionAction | StaticStreamAction)
                or is_dependency_stream(value)
                or is_sync_action(value)
                or is_typed_property(value)
                or is_declared_action(value)
            )
        )
    )
    for name in names:
        field = getattr_static(owner, name, None)
        if isinstance(field, ActionGroupDependency) and (
            annotations.get(name, object()) in (None, type(None), "None")
            or is_invocation_dependency(field, owner)
        ):
            continue
        yield name, getattr(owner, name, None)


def action_bindings(
    action: CallableActionable[..., object], *sources: object
) -> Iterator[Binding]:
    return bindings(
        *sources,
        action,
        action.__call__,
        getattr_static(action, "__call__", None),
    )


def is_declared_action(
    value: object,
) -> TypeGuard[CallableActionable[..., object]]:
    return (
        callable(value)
        and not isinstance(value, type)
        and not is_native_group(value)
        and next(action_bindings(value), None) is not None
    )


def is_native_action(
    member: object, owner: object, name: str
) -> TypeGuard[CallableActionable[..., object]]:
    if (
        isinstance(member, FunctionAction | Action)
        or is_dependency_stream(member)
        or is_sync_action(member)
        or is_declared_action(member)
    ):
        return True
    # DataS guards configured operations with a callable that wraps the action.
    return (
        callable(member)
        and isinstance(owner, DataS)
        and name in owner.operations
        and isinstance(
            getattr_static(member, "__wrapped__", None), FunctionAction
        )
        and next(
            bindings(getattr_static(type(owner), name, None), member), None
        )
        is not None
    )


def native_members(owner: object) -> tuple[tuple[str, object], ...]:
    return tuple(
        (name, member)
        for name, member in members(owner)
        if is_native_action(member, owner, name) or is_native_group(member)
    )


def group_path(
    owner: object,
    children: tuple[tuple[str, object], ...],
    groups: tuple[ActionGroup, ...],
    generated: int = 0,
) -> tuple[ActionGroup, ...]:
    if not is_native_group(owner):
        return groups
    count = generated + sum(
        is_native_action(member, owner, name) for name, member in children
    )
    return (
        *groups,
        ActionGroup(
            type(owner).__name__, count, id(owner), isinstance(owner, DataS)
        ),
    )


def generated_actions(
    owner: object,
    groups: tuple[ActionGroup, ...],
    declared: tuple[Binding, ...],
    group_bindings: tuple[Binding, ...],
) -> Iterator[BoundAction]:
    factories = dict.fromkeys(
        binding
        for binding in declared
        if isinstance(binding, GroupActionBinding)
    )
    for binding in factories:
        for generated in binding.bind(owner, groups):
            yield generated._replace(group_bindings=group_bindings)


def actions(
    owner: object,
    groups: tuple[ActionGroup, ...] = (),
    group_bindings: tuple[Binding, ...] = (),
    parents: tuple[int, ...] = (),
) -> Iterator[BoundAction]:
    if id(owner) in parents:
        raise FastSproutError(
            f"Cyclic public action group {type(owner).__qualname__}"
        )
    children = native_members(owner)
    parent_groups = groups
    groups = group_path(owner, children, parent_groups)
    declared = tuple(bindings(type(owner)))
    group_bindings = (*declared, *group_bindings)
    generated = tuple(
        generated_actions(owner, groups, declared, group_bindings)
    )
    groups = group_path(owner, children, parent_groups, len(generated))
    yield from (
        action._replace(groups=(*groups, *action.groups[len(groups) :]))
        for action in generated
    )
    for name, member in children:
        if is_native_action(member, owner, name):
            source = (
                type(owner)
                if isinstance(owner, DataS) and name in owner.operations
                else owner
            )
            metadata = tuple(
                action_bindings(member, getattr_static(source, name, None))
            )
            yield BoundAction(member, name, groups, metadata, group_bindings)
        else:
            if (provider := group_provider(owner)) is not None:
                bind_public_member(member, provider, name)
            yield from actions(
                member, groups, group_bindings, (*parents, id(owner))
            )


def public_actions(
    facade: Facadeable,
    declared_facade: type[Facadeable],
    distribution: Distribution | None,
) -> Iterator[BoundAction]:
    @cache
    def major() -> int | None:
        return module_major(declared_facade, distribution)

    facade_name = declared_facade.__name__
    name = facade_name.removesuffix("Facade") or facade_name
    if distribution is not None:
        name = distribution.name
    for action in actions(facade):
        yield action._replace(
            read_module_major=major,
            module_name=name,
            module_key=declared_facade,
        )
