"""Concrete public facades with standard Python help."""

import pydoc
import sys
from inspect import getattr_static, getclosurevars
from typing import ClassVar, get_origin, get_type_hints

from fastsprout.actions.action import FunctionAction
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends import DependsClass
from fastsprout.core.depends.providers import group_provider

from .ownership import (
    bind_public_member,
    facade_annotations,
    is_public_capability,
)

__all__ = ["Facade", "resolve_facade_fields"]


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
            marker = DependsClass() if current is missing else current
            setattr(facade, name, await injector.aresolve(marker, hint))


class Facade:
    """Expose a module's public namespace through standard Python help."""

    def __getattribute__(self, name: str) -> object:
        member = super().__getattribute__(name)
        if name.startswith("_") or not is_public_capability(member):
            return member
        if isinstance(member, FunctionAction):
            member = member.bind_owner(self)
            if member.bound_owner is self:
                return member
        descriptor = getattr_static(type(self), name, None)
        if (
            isinstance(descriptor, property)
            and descriptor.fget is not None
            and "return" in facade_annotations(descriptor.fget)
            and (provider := group_provider(self)) is not None
        ):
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
