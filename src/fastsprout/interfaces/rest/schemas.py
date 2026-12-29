"""Native responses for REST actions."""

from fastapi.sse import ServerSentEvent
from starlette.responses import PlainTextResponse, Response, StreamingResponse

from fastsprout.core import Schema

__all__ = [
    "PlainTextResponseSchema",
    "ResponseSchema",
    "ServerSentEventSchema",
    "StreamingResponseSchema",
]


class ResponseSchema(Response, Schema):
    """A native HTTP response usable as an action result."""


class PlainTextResponseSchema(PlainTextResponse, Schema):
    """A plain text HTTP response usable as an action result."""


class StreamingResponseSchema(StreamingResponse, Schema):
    """A streaming HTTP response usable as an action result."""


class ServerSentEventSchema(ServerSentEvent, Schema):
    """An SSE event usable as an action result."""

    data: object = None
