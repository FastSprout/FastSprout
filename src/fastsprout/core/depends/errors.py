"""Errors raised by dependency resolution."""

from fastsprout.core.exceptions import FastSproutError

__all__ = ["DependencyTypeError"]


class DependencyTypeError(FastSproutError, TypeError):
    """A dependency cannot be resolved with the given type or invocation."""
