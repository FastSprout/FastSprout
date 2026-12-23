"""Find the underlying Python function for an action or callable."""

import inspect
from functools import partial
from types import FunctionType, MethodType
from typing import cast

from fastsprout.actions.action import Action, FunctionAction

__all__ = ["original_function"]


def callable_target(action: object) -> object:
    if issubclass(type(action), type):
        return inspect.getattr_static(type(action), "__call__", None)
    wrapped = inspect.getattr_static(action, "__wrapped__", None)
    target = (
        wrapped
        if type(wrapped) in (FunctionType, MethodType)
        or issubclass(type(wrapped), FunctionAction)
        else inspect.getattr_static(type(action), "__call__", None)
    )
    return (
        target.__func__
        if type(target) is classmethod or type(target) is staticmethod
        else target
    )


def unwrap_partial(action: object) -> object:
    while issubclass(type(action), partial):
        action = partial.func.__get__(cast(partial[object], action))
    return action


def unwrap_function(action: object) -> FunctionType | None:
    seen: set[int] = set()
    while type(action) in (FunctionType, MethodType) or issubclass(
        type(action), FunctionAction
    ):
        if type(action) is MethodType:
            action = action.__func__
        if id(action) in seen:
            break
        seen.add(id(action))
        wrapped = inspect.getattr_static(action, "__wrapped__", None)
        if wrapped is None:
            return action if type(action) is FunctionType else None
        action = unwrap_partial(wrapped)
    return None


def original_function(action: object) -> FunctionType | None:
    if issubclass(type(action), Action):
        action = inspect.getattr_static(type(action), "__call__", None)
    action = unwrap_partial(action)
    if type(action) is not FunctionType and type(action) is not MethodType:
        action = callable_target(action)
    return unwrap_function(action)
