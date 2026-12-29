"""Inspect members declared by a group and its bases."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from inspect import (
    getattr_static,
    isasyncgenfunction,
    iscoroutinefunction,
    isfunction,
    isgeneratorfunction,
)
from sys import modules
from typing import TypeGuard

from fastsprout.actions.action import FunctionAction
from fastsprout.core.depends.invocation import is_sync_action

__all__ = ["group_members", "is_function_action", "is_sync_function"]


def is_sync_function(target: object) -> TypeGuard[Callable[..., object]]:
    source = target
    if not isfunction(target):
        if getattr_static(type(target), "__get__", None) is None:
            return False
        source = getattr_static(target, "__wrapped__", None)
        if isfunction(source) and is_sync_action(target):
            return False
    return (
        callable(target)
        and isfunction(source)
        and not (
            iscoroutinefunction(source)
            or isasyncgenfunction(source)
            or isgeneratorfunction(source)
        )
    )


def is_function_action(value: object) -> TypeGuard[FunctionAction[..., object]]:
    return isinstance(value, FunctionAction)


def group_members(owner: type[object]) -> Iterator[tuple[str, object]]:
    datas_module = modules.get(
        "fastsprout.actions.service.datas.implementation.service"
    )
    datas = getattr(datas_module, "DataS", None)
    is_crud = isinstance(datas, type) and issubclass(owner, datas)
    members = {
        name: member
        for base in reversed(owner.__mro__)
        for name, member in vars(base).items()
    }
    for name, member in members.items():
        if not name.startswith("_") and not (
            is_crud
            and (
                name == "apply_filters"
                or member is getattr_static(datas, name, None)
            )
        ):
            yield name, member
