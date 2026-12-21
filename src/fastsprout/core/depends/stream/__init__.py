"""Dependency-aware stream lifecycles."""

from collections.abc import AsyncGenerator, Callable
from functools import partial
from inspect import Parameter, isasyncgenfunction, signature
from types import FunctionType, MethodType
from typing import TypeGuard

from .worker import STREAM_WRAPPER

__all__ = [
    "STREAM_MARKER",
    "is_async_stream",
    "is_dependency_stream",
    "prepare_stream_source",
]

STREAM_MARKER = "__fastsprout_dependency_stream__"


def is_dependency_stream(
    value: object,
) -> TypeGuard[Callable[..., AsyncGenerator[object, None]]]:
    if isasyncgenfunction(value):
        return bool(getattr(value, STREAM_MARKER, False))
    function = value.__func__ if isinstance(value, MethodType) else value
    return (
        isinstance(function, FunctionType)
        and bool(vars(function).get(STREAM_MARKER))
        and vars(function).get(STREAM_WRAPPER) is function
    )


def is_async_stream(
    value: object,
) -> TypeGuard[Callable[..., AsyncGenerator[object, None]]]:
    if isinstance(value, partial):
        return is_async_stream(value.func)
    return isasyncgenfunction(value) or is_dependency_stream(value)


def prepare_stream_source(
    function: Callable[..., object],
    source: Callable[..., object],
    wrapper: object,
) -> bool:
    parameters = signature(function, follow_wrapped=False)
    variadic = {Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD}
    forwarding = function is not wrapper and all(
        p.kind in variadic for p in parameters.parameters.values()
    )
    if function is not wrapper and not forwarding:
        vars(source)["__signature__"] = parameters
    return forwarding
