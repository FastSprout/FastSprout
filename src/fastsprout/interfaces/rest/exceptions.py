"""Exceptions raised by FastSprout REST actions."""

from fastapi import HTTPException as NativeHTTPException
from fastapi import WebSocketException as NativeWebSocketException
from fastapi.exceptions import (
    RequestValidationError,
    WebSocketRequestValidationError,
)

from fastsprout.core.exceptions import FastSproutError

__all__ = [
    "HTTPException",
    "RESTRequestValidationError",
    "RESTWebSocketRequestValidationError",
    "WebSocketException",
]


class HTTPError(NativeHTTPException, FastSproutError):
    """Report an HTTP error through FastSprout and FastAPI."""


HTTPException = HTTPError


class WebSocketError(NativeWebSocketException, FastSproutError):
    """Close a WebSocket with a code and an optional reason."""


WebSocketException = WebSocketError


class RESTRequestValidationError(RequestValidationError, FastSproutError):
    """A generated REST endpoint could not validate the request body."""


class RESTWebSocketRequestValidationError(
    WebSocketRequestValidationError, FastSproutError
):
    """A WebSocket action could not validate its request."""
