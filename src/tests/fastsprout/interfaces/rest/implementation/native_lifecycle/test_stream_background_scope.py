"""Compare native dependency scopes around streamed background tasks."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import nullcontext
from functools import partial
from typing import Annotated, Literal

import pytest
from fastapi import Depends, FastAPI
from starlette.background import BackgroundTask

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.rest import Rest, StreamingResponseSchema, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class ValueSchema(BaseSchema):
    value: str


async def resource(events: list[str]) -> AsyncIterator[ValueSchema]:
    events.append("open")
    try:
        yield ValueSchema(value="hello")
    except FastSproutError:
        events.append("error")
        raise
    finally:
        events.append("close")


async def background(events: list[str], fails: bool) -> None:
    events.append("background")
    if fails:
        raise FastSproutError("background failed")


@pytest.mark.parametrize(
    ("scope", "fails", "expected"),
    [
        ("function", False, ["open", "close", "stream", "background"]),
        ("function", True, ["open", "close", "stream", "background"]),
        ("request", False, ["open", "stream", "background", "close"]),
        ("request", True, ["open", "stream", "background", "error", "close"]),
    ],
)
async def test_stream_background_respects_native_scope(
    scope: Literal["function", "request"], fails: bool, expected: list[str]
) -> None:
    events: list[str] = []
    dependency = partial(resource, events)
    expectation = (
        partial(pytest.raises, FastSproutError, match="background failed")
        if fails
        else nullcontext
    )

    async def values(
        value: Annotated[ValueSchema, Depends(dependency, scope=scope)],
    ) -> StreamingResponseSchema:
        async def body() -> AsyncIterator[str]:
            events.append("stream")
            yield value.value

        return StreamingResponseSchema(
            body(), background=BackgroundTask(background, events, fails)
        )

    native = FastAPI()
    native.get("/values")(values)
    exposed = rest.query(values)

    class Public(Facade):
        stream: Callable[..., Awaitable[StreamingResponseSchema]] = exposed

    api = Rest()
    api.include(Module(Public))
    async with TestRest(native) as client:
        with expectation():
            native_response = await client.get("/values")
    native_events = events.copy()
    events.clear()

    async with TestRest(api.asgi(Boot(api))) as client:
        with expectation():
            response = await client.get("/api/public/v0/stream")

    if not fails:
        assert response.status_code == native_response.status_code == 200
        assert response.content == native_response.content == b"hello"
    assert events == native_events == expected
