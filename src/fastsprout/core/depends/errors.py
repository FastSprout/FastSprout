"""Errors raised by dependency resolution."""

from collections.abc import Callable
from inspect import BoundArguments

from fastsprout.core.exceptions import FastSproutError

__all__ = [
    "CircularDependencyError",
    "DependencyScopeError",
    "DependencyTypeError",
    "invoke_provider",
]


class CircularDependencyError(FastSproutError, RuntimeError):
    """A dependency provider recursively requires itself."""


class DependencyTypeError(FastSproutError, TypeError):
    """A dependency cannot be resolved with the given type or invocation."""


class DependencyScopeError(FastSproutError, RuntimeError):
    """A dependency requires an active resource scope."""


def invoke_provider(
    provider: Callable[..., object], bound: BoundArguments
) -> object:
    try:
        return provider(*bound.args, **bound.kwargs)
    except TypeError as original:
        traceback = original.__traceback__
        if traceback is None or traceback.tb_next is None:
            try:
                bound.signature.bind(*bound.args, **bound.kwargs)
            except TypeError as error:
                name = getattr(
                    provider, "__qualname__", type(provider).__qualname__
                )
                raise DependencyTypeError(
                    f"Cannot invoke dependency provider {name}: {error}"
                ) from original
        raise
