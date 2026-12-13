"""Inspect members declared by a group and its bases."""

from __future__ import annotations

from collections.abc import Iterator
from importlib import import_module
from inspect import getattr_static
from typing import TYPE_CHECKING, TypeGuard

if TYPE_CHECKING:
    from fastsprout.actions.action import FunctionAction

__all__ = ["group_members", "is_function_action"]


def is_function_action(value: object) -> TypeGuard[FunctionAction[..., object]]:
    return isinstance(
        value, import_module("fastsprout.actions.action").FunctionAction
    )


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
