"""Typed multipart input for REST actions."""

from typing import BinaryIO, Self

import pydantic_core.core_schema as core_schema
from fastapi import UploadFile as FastAPIUploadFile
from fastapi.sse import ServerSentEvent
from pydantic import GetCoreSchemaHandler
from starlette.datastructures import Headers
from starlette.datastructures import UploadFile as StarletteUploadFile
from starlette.responses import PlainTextResponse, Response, StreamingResponse

from fastsprout.core import Schema

__all__ = [
    "PlainTextResponseSchema",
    "ResponseSchema",
    "ServerSentEventSchema",
    "StreamingResponseSchema",
    "UploadFile",
    "ValidedUploadFile",
]


class ResponseSchema(Response, Schema):
    """A native HTTP response usable as an action result."""


class PlainTextResponseSchema(PlainTextResponse, Schema):
    """A plain text HTTP response usable as an action result."""


class StreamingResponseSchema(StreamingResponse, Schema):
    """A streaming HTTP response usable as an action result."""


class ServerSentEventSchema(ServerSentEvent, Schema):
    """An SSE event usable as an action result."""

    data: object | None = None


class UploadFile(StarletteUploadFile, Schema):
    """A file received in a multipart REST request."""

    @classmethod
    def __get_pydantic_core_schema__(
        cls, source: type, handler: GetCoreSchemaHandler
    ) -> core_schema.CoreSchema:
        def adapt(upload: StarletteUploadFile) -> Self:
            if isinstance(upload, cls):
                return upload
            return cls(
                upload.file,
                size=upload.size,
                filename=upload.filename,
                headers=upload.headers,
            )

        return core_schema.no_info_after_validator_function(
            adapt, handler.generate_schema(FastAPIUploadFile)
        )


class ValidedUploadFile(UploadFile):
    def __init__(
        self,
        file: BinaryIO,
        *,
        size: int,
        filename: str,
        headers: Headers,
    ) -> None:
        self.filename = filename
        self.file = file
        self.size = size
        self.headers = headers
