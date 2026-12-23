"""Bind public action groups to their owning module."""

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from functools import cached_property, partial
from inspect import getattr_static
from types import MemberDescriptorType, new_class

from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends.invocation import (
    is_dependency_stream,
    is_sync_action,
)
from fastsprout.core.depends.providers import (
    bind_group_provider,
    bind_unowned_group,
    check_group_owner,
    current_provider,
    group_provider,
    unbind_group_provider,
    use_group_provider,
)
from fastsprout.core.depends.stream.action import StaticStreamAction

from .class_action import Action, reject_dataclass_action
from .function_action import FunctionAction

__all__ = [
    "ActionTypeError",
    "action_sources",
    "bind_private_member",
    "bind_public_member",
    "check_action_members",
    "class_members",
    "closed_function_provider",
    "group_property_scope",
    "is_native_group",
    "prepare_group_properties",
    "weak_group",
]

GROUP_PROPERTIES = "__fastsprout_group_properties__"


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


def is_native_group(member: object) -> bool:
    native = getattr_static(type(member), "__action_group__", False) is True
    if native:
        reject_dataclass_action(type(member))
    return native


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


def class_members(value: object) -> dict[str, object]:
    return {
        name: member
        for base in reversed(type(value).__mro__)
        for name, member in vars(base).items()
    }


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


def claim(
    member: object,
    provider: Callable[[], DependencyInjector],
    field: str,
    rollback: ExitStack,
) -> bool:
    if bind_unowned_group(member, provider, field):
        rollback.callback(unbind_group_provider, member, provider)
        return True
    return False


def bind_owned(
    member: object,
    provider: Callable[[], DependencyInjector],
    field: str,
    rollback: ExitStack,
) -> None:
    if not claim(member, provider, field, rollback):
        check_group_owner(member, provider, field)


def bind_group_child(
    child: object,
    provider: Callable[[], DependencyInjector],
    field: str,
    seen: set[int],
    rollback: ExitStack,
    *,
    public: bool,
) -> None:
    if is_native_group(child):
        bind_group_tree(child, provider, field, seen, rollback, public=public)
    elif isinstance(child, Action):
        reject_dataclass_action(type(child))
        if public:
            bind_owned(child, provider, field, rollback)
        else:
            claim(child, provider, field, rollback)


def bind_group_tree(
    group: object,
    provider: Callable[[], DependencyInjector],
    field: str,
    seen: set[int],
    rollback: ExitStack,
    *,
    public: bool,
) -> None:
    if id(group) in seen:
        return
    seen.add(id(group))
    if public:
        check_action_members(group, provider, field)
        bind_owned(group, provider, field, rollback)
    elif not claim(group, provider, field, rollback):
        return
    for name, child in public_members(group):
        bind_group_child(
            child, provider, f"{field}.{name}", seen, rollback, public=public
        )


def bind_private_member(
    member: object, provider: Callable[[], DependencyInjector], field: str
) -> None:
    if is_native_group(member):
        with ExitStack() as rollback:
            bind_group_tree(
                member, provider, field, set(), rollback, public=False
            )
            rollback.pop_all()
    elif isinstance(member, Action):
        reject_dataclass_action(type(member))
        bind_unowned_group(member, provider, field)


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
            bind_group_tree(
                member, provider, field, set(), rollback, public=True
            )
            rollback.pop_all()
        return member
    if isinstance(member, Action):
        bind_group_provider(member, provider, field)
        return member
    check_action_owner(member, provider, field)
    return None


def closed_function_provider() -> DependencyInjector:
    raise FastSproutError("Module activation is closed")


@contextmanager
def group_property_scope(group: object) -> Iterator[None]:
    with ExitStack() as stack:
        try:
            stack.enter_context(use_group_provider(group))
        except FastSproutError:
            token = current_provider.set(closed_function_provider)
            stack.callback(current_provider.reset, token)
        yield


def prepare_group_properties[T](group: type[T]) -> type[T]:
    getattribute = group.__getattribute__
    if getattr(getattribute, GROUP_PROPERTIES, False):
        return group

    def read(instance: T, name: str) -> object:
        if name.startswith("_") or not isinstance(
            getattr_static(type(instance), name, None),
            property | cached_property,
        ):
            return getattribute(instance, name)
        with group_property_scope(instance):
            value: object = getattribute(instance, name)
        if (is_native_group(value) or isinstance(value, Action)) and (
            provider := group_provider(instance)
        ) is not None:
            bind_public_member(
                value, provider, f"{type(instance).__qualname__}.{name}"
            )
        return value

    vars(read)[GROUP_PROPERTIES] = True
    type.__setattr__(group, "__getattribute__", read)
    return group
