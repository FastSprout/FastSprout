"""Exceptions raised by FastSprout REST actions."""

from fastapi import HTTPException as NativeHTTPException

from fastsprout.core.exceptions import FastSproutError

__all__ = ["HTTPException"]


class HTTPError(NativeHTTPException, FastSproutError):
    """Report an HTTP error through FastSprout and FastAPI."""


HTTPException = HTTPError
