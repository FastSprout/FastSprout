"""Select the native actions exposed through an active public facade."""

from collections.abc import Callable, Iterator
from functools import cache
from importlib.metadata import Distribution
from inspect import getattr_static, getfile
from pathlib import Path
from tomllib import load
from typing import TypeGuard

from packaging.version import InvalidVersion, Version

from fastsprout.actions.action import Action, FunctionAction
from fastsprout.actions.service import DataS
from fastsprout.core.depends.invocation import (
    is_dependency_stream,
    is_sync_action,
)
from fastsprout.core.depends.providers import group_provider
from fastsprout.core.depends.stream_action import StaticStreamAction
from fastsprout.core.exceptions import FastSproutError
from fastsprout.interfaces.common import (
    ActionGroup,
    Binding,
    BoundAction,
    bindings,
)

from ..protocols import Facadeable
from .ownership import (
    bind_public_member,
    class_members,
    declared_fields,
    is_native_group,
    is_typed_property,
)

__all__ = ["public_actions"]


def source_version(facade: type[Facadeable]) -> object:
    try:
        source = Path(getfile(facade)).resolve()
    except (OSError, TypeError):
        return None
    for parent in source.parents:
        project = parent / "pyproject.toml"
        if project.is_file():
            try:
                with project.open("rb") as file:
                    return load(file).get("project", {}).get("version")
            except (OSError, ValueError, AttributeError) as error:
                raise FastSproutError(
                    f"Invalid module metadata in {project}"
                ) from error
    return None


def module_major(
    facade: type[Facadeable], distribution: Distribution | None
) -> int | None:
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
        raise FastSproutError(
            f"Invalid module version for {facade.__qualname__}"
        ) from error
    raise FastSproutError(f"Invalid module version for {facade.__qualname__}")


def members(owner: object) -> Iterator[tuple[str, object]]:
    names = declared_fields(owner)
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
            )
        )
    )
    for name in names:
        if not name.startswith("_"):
            yield name, getattr(owner, name, None)


def is_native_action(
    member: object, owner: object, name: str
) -> TypeGuard[Callable[..., object]]:
    if (
        isinstance(member, FunctionAction | Action)
        or is_dependency_stream(member)
        or is_sync_action(member)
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
) -> tuple[ActionGroup, ...]:
    if not is_native_group(owner):
        return groups
    count = sum(
        is_native_action(member, owner, name) for name, member in children
    )
    return (
        *groups,
        ActionGroup(
            type(owner).__name__, count, id(owner), isinstance(owner, DataS)
        ),
    )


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
    groups = group_path(owner, children, groups)
    group_bindings = (*bindings(type(owner)), *group_bindings)
    for name, member in children:
        if is_native_action(member, owner, name):
            source = (
                type(owner)
                if isinstance(owner, DataS) and name in owner.operations
                else owner
            )
            metadata = tuple(
                bindings(
                    getattr_static(source, name, None), member, member.__call__
                )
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

    for action in actions(facade):
        yield action._replace(read_module_major=major)
