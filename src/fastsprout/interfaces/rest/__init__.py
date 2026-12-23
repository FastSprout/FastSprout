"""Declare HTTP exposure on native actions and serve them with FastAPI."""

from importlib import import_module
from sys import modules
from typing import TYPE_CHECKING

from .declaration import rest
from .protocols import Serveable

__all__ = [
    "APIKeyCookie",
    "APIKeyHeader",
    "APIKeyQuery",
    "APIRouter",
    "BackgroundTasks",
    "Body",
    "CORSMiddleware",
    "Cookie",
    "EventSourceResponse",
    "FastAPI",
    "File",
    "Form",
    "HTTPAuthorizationCredentials",
    "HTTPBasic",
    "HTTPBasicCredentials",
    "HTTPBearer",
    "HTTPDigest",
    "HTTPException",
    "Header",
    "JSONResponse",
    "OAuth2",
    "OAuth2AuthorizationCodeBearer",
    "OAuth2PasswordBearer",
    "OAuth2PasswordRequestForm",
    "OAuth2PasswordRequestFormStrict",
    "OpenIdConnect",
    "Path",
    "PlainTextResponseSchema",
    "Query",
    "Request",
    "ResponseSchema",
    "Rest",
    "Security",
    "SecurityScopes",
    "Serveable",
    "ServerSentEventSchema",
    "StreamingResponseSchema",
    "UploadFile",
    "ValidedUploadFile",
    "WebSocket",
    "WebSocketException",
    "rest",
]

if TYPE_CHECKING:
    from fastapi import (
        APIRouter,
        BackgroundTasks,
        Body,
        Cookie,
        FastAPI,
        File,
        Form,
        Header,
        Path,
        Query,
        Request,
        Security,
        WebSocket,
    )
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import JSONResponse
    from fastapi.security import (
        APIKeyCookie,
        APIKeyHeader,
        APIKeyQuery,
        HTTPAuthorizationCredentials,
        HTTPBasic,
        HTTPBasicCredentials,
        HTTPBearer,
        HTTPDigest,
        OAuth2,
        OAuth2AuthorizationCodeBearer,
        OAuth2PasswordBearer,
        OAuth2PasswordRequestForm,
        OAuth2PasswordRequestFormStrict,
        OpenIdConnect,
        SecurityScopes,
    )
    from fastapi.sse import EventSourceResponse

    from .exceptions import HTTPException, WebSocketException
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
        "WebSocketException": ".exceptions",
        **dict.fromkeys(
            (
                "APIKeyCookie",
                "APIKeyHeader",
                "APIKeyQuery",
                "HTTPAuthorizationCredentials",
                "HTTPBasic",
                "HTTPBasicCredentials",
                "HTTPBearer",
                "HTTPDigest",
                "OAuth2",
                "OAuth2AuthorizationCodeBearer",
                "OAuth2PasswordBearer",
                "OAuth2PasswordRequestForm",
                "OAuth2PasswordRequestFormStrict",
                "OpenIdConnect",
                "SecurityScopes",
            ),
            "fastapi.security",
        ),
        "CORSMiddleware": "fastapi.middleware.cors",
        "EventSourceResponse": "fastapi.sse",
        "JSONResponse": "fastapi.responses",
        **dict.fromkeys(
            (
                "APIRouter",
                "BackgroundTasks",
                "Body",
                "Cookie",
                "FastAPI",
                "File",
                "Form",
                "Header",
                "Path",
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
