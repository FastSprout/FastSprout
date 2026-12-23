"""Concrete public facades with standard Python help."""

import pydoc
import sys
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack
from functools import cached_property
from inspect import getattr_static, getclosurevars, isfunction, unwrap
from typing import TYPE_CHECKING, ClassVar, get_origin, get_type_hints
from weakref import ref

from fastsprout.actions.action import FunctionAction
from fastsprout.actions.action.decorator_action import group_action
from fastsprout.actions.action.group_ownership import bind_public_member
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends import DependsClass
from fastsprout.core.depends.invocation import (
    SyncFunctionAction,
    is_sync_action,
)
from fastsprout.core.depends.providers import (
    ModuleProvider,
    bind_group_provider,
    bind_unowned_group,
    current_provider,
    group_provider,
    has_group_provider,
    use_group_provider,
)
from fastsprout.core.depends.stream import is_async_stream
from fastsprout.interfaces.common import bindings
from fastsprout.interfaces.common.declaration import (
    prepare_class_method,
    prepare_static_method,
    prepare_static_stream,
)

from .ownership import (
    facade_annotations,
    is_native_group,
    is_public_capability,
)

__all__ = [
    "Facade",
    "bind_function_field",
    "declared_members",
    "prepare_facade_members",
    "resolve_facade_fields",
    "validate_facade_actions",
]


def declared_members(
    base: type,
    read_annotations: Callable[
        [type | Callable[..., object]], Mapping[str, object]
    ],
) -> Iterator[object]:
    for value in (*vars(base).values(), *read_annotations(base).values()):
        if isinstance(value, property) and value.fget is not None:
            yield from read_annotations(value.fget).values()
        yield (
            value.__func__
            if isinstance(value, staticmethod | classmethod)
            else value
        )


def is_facade_method(member: object, owner: type[object]) -> bool:
    return (
        isfunction(member)
        and member.__code__.co_qualname.rpartition(".")[0] == owner.__qualname__
    )


def defines_facade_action(
    member: Callable[..., object], owner: type[object]
) -> bool:
    source = unwrap(member, stop=lambda value: is_facade_method(value, owner))
    return is_facade_method(source, owner)


def validate_facade_actions(facade: type[object]) -> None:
    members = {
        name: (owner, member)
        for owner in reversed(facade.__mro__)
        for name, member in vars(owner).items()
    }
    for name, (owner, member) in members.items():
        if isinstance(member, staticmethod | classmethod):
            member = member.__func__
        if not (
            callable(member)
            and (
                isinstance(member, FunctionAction)
                or is_sync_action(member)
                or any(bindings(member))
            )
        ):
            continue
        if defines_facade_action(member, owner):
            raise FastSproutError(
                f"{owner.__qualname__}.{name} implements a facade action; "
                "expose a separately defined action or service as a field"
            )


def facade_field_hint(
    base: type[object], name: str, annotation: object, *, implicit: bool
) -> object | None:
    class Field:
        pass

    Field.__annotations__ = {name: annotation}
    annotate = getattr(base, "__annotate__", None) or facade_field_hint
    localns = dict(getclosurevars(annotate).nonlocals) | dict(vars(base))
    try:
        return get_type_hints(
            Field,
            vars(sys.modules[base.__module__]),
            localns,
            include_extras=True,
        )[name]
    except NameError as error:
        if implicit:
            return None
        raise FastSproutError(
            f"Cannot resolve {base.__qualname__}.{name} annotation"
        ) from error


async def resolve_facade_fields(
    facade: object, injector: DependencyInjector
) -> None:
    missing = object()
    fields = {
        name: (base, annotation)
        for base in reversed(type(facade).__mro__)
        for name, annotation in facade_annotations(base).items()
        if not name.startswith("_")
    }
    for name, (base, annotation) in fields.items():
        current = getattr_static(facade, name, missing)
        if current is not missing and not isinstance(current, DependsClass):
            continue
        hint = facade_field_hint(
            base, name, annotation, implicit=current is missing
        )
        if hint is not None and get_origin(hint) is not ClassVar:
            marker = (
                current if isinstance(current, DependsClass) else DependsClass()
            )
            setattr(facade, name, await injector.aresolve(marker, hint))


def prepare_facade_member(member: object, owner: type[object]) -> object:
    if isinstance(member, classmethod | staticmethod) and any(bindings(member)):
        if defines_facade_action(member.__func__, owner):
            return member
        return (
            prepare_class_method(member)
            if isinstance(member, classmethod)
            else prepare_static_method(member)
        )
    if (isfunction(member) and is_sync_action(member)) or (
        is_async_stream(member) and any(bindings(member))
    ):
        if not defines_facade_action(member, owner):
            return (
                SyncFunctionAction(member)
                if is_sync_action(member)
                else prepare_static_stream(member)
            )
    return member


def prepare_facade_members(facade: type[object]) -> None:
    for base in facade.__mro__:
        for name, member in vars(base).items():
            if name.startswith("_"):
                continue
            prepared = (
                group_action(member)
                if type(member) is FunctionAction
                else prepare_facade_member(member, base)
            )
            if prepared is not member:
                setattr(base, name, prepared)


def bind_private_group(facade: object, name: str, member: object) -> None:
    if not name.startswith("_") or not is_native_group(member):
        return
    if has_group_provider(member):
        return
    try:
        ref(member)
    except TypeError:
        # shortcut: slotted groups remain unbound until ownership supports them.
        return
    if (provider := group_provider(facade)) is not None:
        bind_unowned_group(
            member, provider, f"{type(facade).__qualname__}.{name}"
        )


def facade_descriptor(owner: type[object], name: str) -> object:
    if type(owner) is not type:
        return getattr_static(owner, name, None)
    for base in owner.__mro__:
        namespace = vars(base)
        if name in namespace:
            return namespace[name]
    return None


def read_facade_member(facade: "Facade", name: str) -> object:
    if isinstance(
        facade_descriptor(type(facade), name), property | cached_property
    ):
        with ExitStack() as stack:
            try:
                stack.enter_context(use_group_provider(facade))
            except FastSproutError:
                token = current_provider.set(closed_function_provider)
                stack.callback(current_provider.reset, token)
            return super(Facade, facade).__getattribute__(name)
    return super(Facade, facade).__getattribute__(name)


class Facade:
    """Expose a module's public namespace through standard Python help."""

    if TYPE_CHECKING:
        __fastsprout_static_actions__: ClassVar[bool]

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        prepare_facade_members(cls)

    def __getattribute__(self, name: str) -> object:
        member = read_facade_member(self, name)
        if name.startswith("_") or not is_public_capability(member):
            bind_private_group(self, name, member)
            return member
        if isinstance(member, FunctionAction):
            member = member.bind_owner(self)
            if member.bound_owner is self:
                return member
        if (provider := group_provider(self)) is not None:
            bind_public_member(
                member, provider, f"{type(self).__qualname__}.{name}"
            )
        return member

    @classmethod
    def __help__(cls) -> str:
        """Describe the public namespace and contract without activating it."""
        namespace = sys.modules.get(cls.__module__)
        if namespace is not None and cls.__name__ in vars(namespace).get(
            "__all__", ()
        ):
            return pydoc.plain(pydoc.render_doc(namespace))
        return pydoc.plain(pydoc.render_doc(cls))


class FunctionOwner:
    pass


def closed_function_provider() -> DependencyInjector:
    raise FastSproutError("Module activation is closed")


def bind_function_field(
    facade: object,
    field: str,
    member: object,
    provider: ModuleProvider,
    rollback: ExitStack,
) -> None:
    if (
        isinstance(facade, Facade)
        or type(member) is not FunctionAction
        or member.binding_owner is not None
    ):
        return
    name = f"{type(facade).__qualname__}.{field}"
    owner = FunctionOwner()
    bound = member.bind_owner(owner)
    bind_group_provider(owner, provider, name)
    rollback.callback(
        bind_group_provider, owner, closed_function_provider, name
    )
    try:
        setattr(facade, field, bound)
    except (AttributeError, TypeError) as error:
        raise FastSproutError(f"Cannot bind {name} to its module") from error
    rollback.callback(setattr, facade, field, member)
