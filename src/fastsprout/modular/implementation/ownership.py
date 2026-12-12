"""Module ownership of native facade members."""

import sys
from collections.abc import Callable, Mapping
from functools import partial
from inspect import get_annotations, getattr_static
from types import MemberDescriptorType

from fastsprout.actions.action import Action, FunctionAction
from fastsprout.actions.action.function_action import (
    GroupFunctionAction,
    MethodAction,
)
from fastsprout.core import DependencyInjector
from fastsprout.core.depends.providers import (
    bind_group_provider,
    check_group_owner,
)

read_annotations = get_annotations
if sys.version_info >= (3, 14):  # pragma: no cover
    import annotationlib

    read_annotations = partial(
        annotationlib.get_annotations, format=annotationlib.Format.STRING
    )

__all__ = [
    "bind_public_member",
    "class_members",
    "declared_fields",
    "facade_annotations",
    "has_native_receiver",
    "is_native_group",
    "is_public_capability",
    "is_typed_property",
]


def facade_annotations(
    owner: type[object] | Callable[..., object],
) -> Mapping[str, object]:
    return read_annotations(owner)


def declared_fields(facade: object) -> dict[str, None]:
    fields: dict[str, None] = {}
    for base in type(facade).__mro__:
        annotations = facade_annotations(base)
        fields.update(
            dict.fromkeys(
                name for name in annotations if not name.startswith("_")
            )
        )
    return fields


def is_typed_property(member: object) -> bool:
    return (
        isinstance(member, property)
        and member.fget is not None
        and "return" in facade_annotations(member.fget)
    )


def is_native_group(member: object) -> bool:
    return getattr_static(type(member), "__action_group__", False) is True


def is_public_capability(member: object) -> bool:
    return isinstance(
        member, Action | FunctionAction | partial
    ) or is_native_group(member)


def check_action_owner(
    action: object, provider: Callable[[], DependencyInjector], field: str
) -> None:
    while isinstance(action, FunctionAction | partial):
        if isinstance(action, FunctionAction):
            check_group_owner(action.binding_owner, provider, field)
            action = action.__wrapped__
        else:
            action = action.func
    if isinstance(action, Action):
        check_group_owner(action, provider, field)


def class_members(value: object) -> dict[str, object]:
    return {
        name: member
        for base in reversed(type(value).__mro__)
        for name, member in vars(base).items()
    }


def has_native_receiver(value: object) -> bool:
    return is_native_group(value) or any(
        isinstance(member, MethodAction | GroupFunctionAction)
        for member in class_members(value).values()
    )


def check_group_actions(
    group: object, provider: Callable[[], DependencyInjector], field: str
) -> None:
    members = class_members(group)
    members.update(getattr(group, "__dict__", {}))
    for name, member in members.items():
        if not name.startswith("_"):
            if isinstance(member, MemberDescriptorType):
                member = getattr(group, name, None)
            path = f"{field}.{name}"
            if is_native_group(member):
                check_group_owner(member, provider, path)
            else:
                check_action_owner(member, provider, path)


def bind_public_member(
    member: object, provider: Callable[[], DependencyInjector], field: str
) -> bool:
    if is_native_group(member):
        check_group_actions(member, provider, field)
        bind_group_provider(member, provider, field)
        return True
    if isinstance(member, Action):
        bind_group_provider(member, provider, field)
        return True
    check_action_owner(member, provider, field)
    return False
