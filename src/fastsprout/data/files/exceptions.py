"""Errors shared by file backends."""

from fastsprout.core.exceptions import FastSproutLookupError

__all__ = ["DataFileNotFoundError"]


class DataFileNotFoundError(FastSproutLookupError, FileNotFoundError):
    """The requested file does not exist in its backend."""
