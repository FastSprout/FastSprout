"""Exceptions raised by FastSprout REST actions."""

from fastapi import HTTPException as NativeHTTPException
from fastapi.exceptions import (
    RequestValidationError,
    WebSocketRequestValidationError,
)

from fastsprout.core.exceptions import FastSproutError

__all__ = [
    "HTTPException",
    "RestRequestValidationError",
    "RestWebSocketRequestValidationError",
]


class HTTPError(NativeHTTPException, FastSproutError):
    """Report an HTTP error through FastSprout and FastAPI."""


HTTPException = HTTPError


class RestRequestValidationError(RequestValidationError, FastSproutError):
    """A generated REST endpoint could not validate the request body."""


class RestWebSocketRequestValidationError(
    WebSocketRequestValidationError, FastSproutError
):
    """A WebSocket action could not validate its request."""
