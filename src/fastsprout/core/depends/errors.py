"""Errors raised by dependency resolution."""

from fastsprout.core.exceptions import FastSproutError

__all__ = [
    "CircularDependencyError",
    "DependencyScopeError",
    "DependencyTypeError",
]


class CircularDependencyError(FastSproutError, RuntimeError):
    """A dependency provider recursively requires itself."""


class DependencyTypeError(FastSproutError, TypeError):
    """A dependency cannot be resolved with the given type or invocation."""


class DependencyScopeError(FastSproutError, RuntimeError):
    """A dependency requires an active resource scope."""
