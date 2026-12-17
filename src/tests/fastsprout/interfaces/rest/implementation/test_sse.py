from collections.abc import AsyncIterator
from typing import Annotated

import pytest
from fastapi import BackgroundTasks, Depends, Header
from fastapi.sse import EventSourceResponse, ServerSentEvent

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.asyncio
@pytest.mark.parametrize("grouped", [False, True])
async def test_sse_resume_and_cleanup_match_native_fastapi(
    grouped: bool,
) -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[list[str]]:
        active = ["resource active"]
        events.append("opened")
        try:
            yield active
        finally:
            active.clear()
            events.append("closed")

    async def updates(
        last_event_id: Annotated[int, Header()],
        tasks: BackgroundTasks,
        active: Annotated[list[str], Depends(resource)],
    ) -> AsyncIterator[ServerSentEvent]:
        tasks.add_task(events.extend, active)
        for offset in (1, 2):
            yield ServerSentEvent(id=str(last_event_id + offset), data=offset)
        events.append("stream ended")

    stream = rest.get("/events", response_class=EventSourceResponse)(updates)

    class Public(Facade):
        events = staticmethod(stream)

    @rest
    class StreamsService:
        events = staticmethod(stream)

    class Grouped(Facade):
        streams: StreamsService

        def __init__(self) -> None:
            self.streams = StreamsService()

    api = Rest()
    api.include(Module(Grouped if grouped else Public))
    app = api.asgi(Boot(api))
    app.get("/native", response_class=EventSourceResponse)(updates)
    headers = {"Last-Event-ID": "41"}

    async with TestRest(app) as client:
        native = await client.get("/native", headers=headers)
        expected_lifetime = events.copy()
        events.clear()
        module = "grouped" if grouped else "public"
        versioned = await client.get(
            f"/api/{module}/v0/events", headers=headers
        )

    assert versioned.status_code == native.status_code == 200
    assert (
        versioned.text
        == native.text
        == "data: 1\nid: 42\n\ndata: 2\nid: 43\n\n"
    )
    assert versioned.headers["content-type"] == native.headers["content-type"]
    assert versioned.headers["cache-control"] == native.headers["cache-control"]
    assert (
        events
        == expected_lifetime
        == [
            "opened",
            "stream ended",
            "resource active",
            "closed",
        ]
    )
