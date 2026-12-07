"""Concrete public facades with standard Python help."""

import pydoc
import sys
from inspect import getattr_static

from fastsprout.actions.action import FunctionAction
from fastsprout.core.depends.providers import group_provider

from .ownership import (
    bind_public_member,
    facade_annotations,
    is_public_capability,
)

__all__ = ["Facade"]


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
