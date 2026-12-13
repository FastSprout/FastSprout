"""Dependency-aware stream lifecycles."""

from collections.abc import Callable
from inspect import Parameter, signature

__all__ = ["is_forwarding_wrapper"]


def is_forwarding_wrapper(
    function: Callable[..., object], wrapper: object
) -> bool:
    parameters = signature(function, follow_wrapped=False).parameters.values()
    variadic = {Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD}
    return function is not wrapper and all(
        p.kind in variadic for p in parameters
    )
