"""Bind public action groups to their owning module."""

from collections.abc import Callable, Iterator
from contextlib import ExitStack
from types import MemberDescriptorType

from fastsprout.actions.action import Action, FunctionAction
from fastsprout.actions.action.class_action import reject_dataclass_action
from fastsprout.core import DependencyInjector
from fastsprout.core.depends.invocation import (
    is_dependency_stream,
    is_sync_action,
)
from fastsprout.core.depends.providers import (
    bind_group_provider,
    bind_unowned_group,
    check_group_owner,
    unbind_group_provider,
)
from fastsprout.core.depends.stream.action import StaticStreamAction

from .ownership import action_sources, class_members, is_native_group

__all__ = ["bind_public_member", "check_action_members"]


def check_action_owner(
    action: object, provider: Callable[[], DependencyInjector], field: str
) -> None:
    for source in action_sources(action):
        if isinstance(source, Action):
            check_group_owner(source, provider, field)
        elif (callable(source) or isinstance(source, StaticStreamAction)) and (
            isinstance(source, FunctionAction | StaticStreamAction)
            or is_dependency_stream(source)
            or is_sync_action(source)
        ):
            owner = getattr(
                source, "__self__", getattr(source, "binding_owner", None)
            )
            check_group_owner(owner, provider, field)


def public_members(owner: object) -> Iterator[tuple[str, object]]:
    members = class_members(owner)
    members.update(getattr(owner, "__dict__", {}))
    for name, member in members.items():
        if not name.startswith("_"):
            if isinstance(member, MemberDescriptorType):
                member = getattr(owner, name, None)
            yield name, member


def check_action_members(
    owner: object, provider: Callable[[], DependencyInjector], field: str
) -> None:
    for name, member in public_members(owner):
        path = f"{field}.{name}"
        if is_native_group(member):
            check_group_owner(member, provider, path)
        else:
            check_action_owner(member, provider, path)


def bound_group(member: object) -> object | None:
    for target in action_sources(member):
        if (
            isinstance(target, FunctionAction)
            or is_dependency_stream(target)
            or is_sync_action(target)
        ):
            owner = getattr(
                target, "binding_owner", getattr(target, "__self__", None)
            )
            if is_native_group(owner):
                return owner
    return None


def bind_owned(
    member: object,
    provider: Callable[[], DependencyInjector],
    field: str,
    rollback: ExitStack,
) -> None:
    if bind_unowned_group(member, provider, field):
        rollback.callback(unbind_group_provider, member, provider)
    else:
        check_group_owner(member, provider, field)


def bind_group_tree(
    group: object,
    provider: Callable[[], DependencyInjector],
    field: str,
    seen: set[int],
    rollback: ExitStack,
) -> None:
    if id(group) in seen:
        return
    seen.add(id(group))
    check_action_members(group, provider, field)
    bind_owned(group, provider, field, rollback)
    for name, child in public_members(group):
        if is_native_group(child):
            bind_group_tree(child, provider, f"{field}.{name}", seen, rollback)
        elif isinstance(child, Action):
            reject_dataclass_action(type(child))
            bind_owned(child, provider, f"{field}.{name}", rollback)


def bind_public_member(
    member: object, provider: Callable[[], DependencyInjector], field: str
) -> object | None:
    if isinstance(member, Action):
        reject_dataclass_action(type(member))
    if (owner := bound_group(member)) is not None:
        check_action_owner(member, provider, field)
        member = owner
    if is_native_group(member):
        with ExitStack() as rollback:
            bind_group_tree(member, provider, field, set(), rollback)
            rollback.pop_all()
        return member
    if isinstance(member, Action):
        bind_group_provider(member, provider, field)
        return member
    check_action_owner(member, provider, field)
    return None
