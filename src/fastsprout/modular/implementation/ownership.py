"""Module ownership of native facade members."""

import sys
from collections.abc import Callable, Iterator, Mapping
from functools import partial
from inspect import get_annotations, getattr_static, signature
from types import GetSetDescriptorType, MemberDescriptorType, ModuleType
from typing import Annotated, get_origin, get_type_hints

from fastsprout.actions.action import Action, FunctionAction
from fastsprout.actions.action.class_action import reject_dataclass_action
from fastsprout.actions.action.function_action import (
    GroupFunctionAction,
    MethodAction,
)
from fastsprout.actions.action.group_dependency import ActionGroupDependency
from fastsprout.core import DependencyInjector
from fastsprout.core.depends import inject_depends
from fastsprout.core.depends.invocation import (
    is_dependency_stream,
    is_sync_action,
)
from fastsprout.core.depends.providers import (
    bind_group_provider,
    check_group_owner,
    use_group_provider,
)
from fastsprout.core.depends.signature import closure_namespace
from fastsprout.core.depends.stream.action import StaticStreamAction

read_annotations: Callable[
    [type[object] | Callable[..., object]], Mapping[str, object]
] = get_annotations
if sys.version_info >= (3, 14):  # pragma: no cover
    # annotationlib is available starting with Python 3.14.
    # pylint: disable-next=local-import
    import annotationlib

    read_annotations = partial(
        annotationlib.get_annotations, format=annotationlib.Format.STRING
    )

__all__ = [
    "action_sources",
    "bind_public_member",
    "check_action_members",
    "class_members",
    "declared_fields",
    "facade_annotations",
    "has_native_receiver",
    "is_invocation_dependency",
    "is_native_group",
    "is_public_capability",
    "is_typed_property",
    "namespace_conflict",
    "private_members",
]


def namespace_conflict(
    sources: tuple[ModuleType, ...], selected: object, facades: frozenset[str]
) -> bool:
    return any(
        source.__name__ in facades
        or competing_module(source, selected, sources[0].__name__)
        for source in sources
    )


def competing_module(
    namespace: ModuleType, selected: object, root: str
) -> bool:
    missing = object()
    for value in vars(namespace).values():
        if isinstance(value, type) or value is selected:
            continue
        facade = getattr_static(value, "facade", missing)
        origin = getattr_static(facade, "__module__", None)
        if all(
            getattr_static(value, field, missing) is not missing
            for field in ("facade", "settings", "configure", "__help__")
        ) and not imported_module(value, origin, root):
            return True
        origin = getattr_static(value, "namespace", missing)
        if all(
            getattr_static(value, field, missing) is not missing
            for field in ("namespace", "settings", "configure")
        ) and not imported_module(value, origin, root):
            return True
    return False


def imported_module(value: object, origin: object, root: str) -> bool:
    if (
        not isinstance(origin, str)
        or origin == root
        or origin.startswith(f"{root}.")
    ):
        return False
    while origin and not root.startswith(f"{origin}."):
        owner = sys.modules.get(origin)
        if isinstance(owner, ModuleType) and any(
            declaration is value for declaration in vars(owner).values()
        ):
            return True
        origin = origin.rpartition(".")[0]
    return False


def facade_annotations(
    owner: type[object] | Callable[..., object],
) -> Mapping[str, object]:
    if isinstance(owner, type) and "__annotations__" in vars(owner):
        return get_annotations(owner)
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
    native = getattr_static(type(member), "__action_group__", False) is True
    if native:
        reject_dataclass_action(type(member))
    return native


def is_plain_class(provider: object) -> bool:
    return (
        isinstance(provider, type)
        and not getattr_static(provider, "_is_protocol", False)
        and getattr_static(provider, "__action_group__", False) is not True
        and getattr_static(provider, "__new__") is object.__new__
        and getattr_static(type(provider), "__call__") is type.__call__
    )


def is_invocation_dependency(
    field: ActionGroupDependency[object], owner: object
) -> bool:
    with use_group_provider(owner):
        provider = inject_depends.provider(field.marker, field.annotation)
    if isinstance(provider, type):
        return is_plain_class(provider)
    try:
        localns = closure_namespace(provider)
        result = signature(
            provider, locals=localns, eval_str=True
        ).return_annotation
        if isinstance(result, str) or get_origin(result) is Annotated:
            result = get_type_hints(provider, localns=localns).get("return")
    except (NameError, TypeError, ValueError):
        return True
    return getattr_static(result, "__action_group__", False) is not True


def is_public_capability(member: object) -> bool:
    return (
        isinstance(member, Action | FunctionAction | partial)
        or is_native_group(member)
        or is_sync_action(member)
    )


def action_sources(action: object) -> Iterator[object]:
    seen: set[int] = set()
    while id(action) not in seen:
        seen.add(id(action))
        yield action
        get = getattr_static if isinstance(action, FunctionAction) else getattr
        if isinstance(action, partial):
            action = action.func
        elif (callable(action) or isinstance(action, StaticStreamAction)) and (
            wrapped := get(action, "__wrapped__", None)
        ) is not None:
            action = wrapped
        else:
            break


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


def class_members(value: object) -> dict[str, object]:
    return {
        name: member
        for base in reversed(type(value).__mro__)
        for name, member in vars(base).items()
    }


def slot_value(owner: object, slot: MemberDescriptorType) -> object:
    try:
        return slot.__get__(owner, type(owner))
    except AttributeError:
        return None


def private_members(owner: object) -> Iterator[tuple[str, object]]:
    members = class_members(owner)
    dictionary = members.get("__dict__")
    if isinstance(dictionary, GetSetDescriptorType):
        members.update(dictionary.__get__(owner, type(owner)))
    for name in (name for name in members if name.startswith("_")):
        if isinstance(member := members[name], MemberDescriptorType):
            member = slot_value(owner, member)
        if is_native_group(member) or isinstance(member, Action):
            yield name, member


def has_native_receiver(value: object) -> bool:
    return is_native_group(value) or any(
        isinstance(
            member, MethodAction | GroupFunctionAction | StaticStreamAction
        )
        or is_dependency_stream(member)
        or is_sync_action(member)
        for member in class_members(value).values()
    )


def check_action_members(
    owner: object, provider: Callable[[], DependencyInjector], field: str
) -> None:
    members = class_members(owner)
    members.update(getattr(owner, "__dict__", {}))
    for name, member in members.items():
        if not name.startswith("_"):
            if isinstance(member, MemberDescriptorType):
                member = getattr(owner, name, None)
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


def bind_public_member(
    member: object, provider: Callable[[], DependencyInjector], field: str
) -> object | None:
    if isinstance(member, Action):
        reject_dataclass_action(type(member))
    if (owner := bound_group(member)) is not None:
        check_action_owner(member, provider, field)
        member = owner
    if is_native_group(member):
        check_action_members(member, provider, field)
        bind_group_provider(member, provider, field)
        return member
    if isinstance(member, Action):
        bind_group_provider(member, provider, field)
        return member
    check_action_owner(member, provider, field)
    return None
