"""Declare HTTP exposure on native actions and serve them with FastAPI."""

from importlib import import_module
from sys import modules
from typing import TYPE_CHECKING

from .declaration import rest
from .protocols import Serveable

__all__ = [
    "APIRouter",
    "BackgroundTasks",
    "CORSMiddleware",
    "EventSourceResponse",
    "FastAPI",
    "Form",
    "HTTPAuthorizationCredentials",
    "HTTPBearer",
    "HTTPException",
    "Header",
    "JSONResponse",
    "PlainTextResponseSchema",
    "Query",
    "Request",
    "ResponseSchema",
    "Rest",
    "Security",
    "Serveable",
    "ServerSentEventSchema",
    "StreamingResponseSchema",
    "UploadFile",
    "ValidedUploadFile",
    "WebSocket",
    "rest",
]

if TYPE_CHECKING:
    from fastapi import (
        APIRouter,
        BackgroundTasks,
        FastAPI,
        Form,
        Header,
        Query,
        Request,
        Security,
        WebSocket,
    )
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import JSONResponse
    from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
    from fastapi.sse import EventSourceResponse

    from .exceptions import HTTPException
    from .implementation import Rest
    from .schemas import (
        PlainTextResponseSchema,
        ResponseSchema,
        ServerSentEventSchema,
        StreamingResponseSchema,
        UploadFile,
        ValidedUploadFile,
    )
else:
    exports = {
        "Rest": ".implementation",
        "HTTPException": ".exceptions",
        "HTTPAuthorizationCredentials": "fastapi.security",
        "HTTPBearer": "fastapi.security",
        "CORSMiddleware": "fastapi.middleware.cors",
        "EventSourceResponse": "fastapi.sse",
        "JSONResponse": "fastapi.responses",
        **dict.fromkeys(
            (
                "APIRouter",
                "BackgroundTasks",
                "FastAPI",
                "Form",
                "Header",
                "Query",
                "Request",
                "Security",
                "WebSocket",
            ),
            "fastapi",
        ),
        **dict.fromkeys(
            (
                "PlainTextResponseSchema",
                "ResponseSchema",
                "ServerSentEventSchema",
                "StreamingResponseSchema",
                "UploadFile",
                "ValidedUploadFile",
            ),
            ".schemas",
        ),
    }

    def __getattr__(name: str) -> object:
        if (source := exports.get(name)) is not None:
            # Typing-only REST exports can be imported without FastAPI.
            # pylint: disable-next=lazy-import
            return getattr(import_module(source, __name__), name)
        return object.__getattribute__(modules[__name__], name)
