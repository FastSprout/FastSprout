"""Inspect members declared by a group and its bases."""

from collections.abc import Iterator
from importlib import import_module
from inspect import getattr_static

__all__ = ["group_members"]


def group_members(owner: type[object]) -> Iterator[tuple[str, object]]:
    crud = import_module("fastsprout.actions.service").DataS
    is_crud = issubclass(owner, crud)
    members = {
        name: member
        for base in reversed(owner.__mro__)
        for name, member in vars(base).items()
    }
    for name, member in members.items():
        if not name.startswith("_") and not (
            is_crud and member is getattr_static(crud, name, None)
        ):
            yield name, member
