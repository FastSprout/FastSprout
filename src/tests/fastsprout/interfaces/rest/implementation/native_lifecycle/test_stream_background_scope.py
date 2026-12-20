"""Compare native dependency scopes around streamed background tasks."""

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated, Literal

import pytest
from fastapi import Depends, FastAPI
from starlette.background import BackgroundTask

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, StreamingResponseSchema, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.parametrize("scope", ["function", "request"])
async def test_stream_background_respects_native_scope(
    scope: Literal["function", "request"],
) -> None:
    events: list[str] = []

    class ValueSchema(BaseSchema):
        value: str

    async def resource() -> AsyncIterator[ValueSchema]:
        events.append("open")
        try:
            yield ValueSchema(value="hello")
        finally:
            events.append("close")

    async def values(
        value: Annotated[ValueSchema, Depends(resource, scope=scope)],
    ) -> StreamingResponseSchema:
        async def body() -> AsyncIterator[str]:
            events.append("stream")
            yield value.value

        return StreamingResponseSchema(
            body(), background=BackgroundTask(events.append, "background")
        )

    native = FastAPI()
    native.get("/values")(values)
    exposed = rest.query(values)

    class Public(Facade):
        stream: Callable[..., Awaitable[StreamingResponseSchema]] = exposed

    api = Rest()
    api.include(Module(Public))
    async with TestRest(native) as client:
        native_response = await client.get("/values")
    native_events = events.copy()
    events.clear()

    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/public/v0/stream")

    assert response.status_code == native_response.status_code == 200
    assert response.content == native_response.content == b"hello"
    expected = (
        ["open", "close", "stream", "background"]
        if scope == "function"
        else ["open", "stream", "background", "close"]
    )
    assert events == native_events == expected
