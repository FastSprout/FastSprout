from collections.abc import AsyncIterator
from contextlib import nullcontext
from contextvars import ContextVar

from anyio import CancelScope
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from httpx import ASGITransport, AsyncClient
from starlette.types import Receive, Scope, Send


class Body:
    def __init__(self, state: ContextVar[str]) -> None:
        self.state = state
        self.sent = False

    def __aiter__(self) -> "Body":
        return self

    async def __anext__(self) -> bytes:
        if self.sent:
            raise StopAsyncIteration
        self.sent = True
        self.state.set("stream")
        return b"data"


class CloseableBody(Body):
    async def aclose(self) -> None:
        pass


class NamedBody(Body):
    def __init__(self, state: ContextVar[str], value: str) -> None:
        super().__init__(state)
        self.value = value

    async def __anext__(self) -> bytes:
        if self.sent:
            raise StopAsyncIteration
        self.sent = True
        self.state.set(self.value)
        return self.value.encode()


class PartialResponse(StreamingResponse):
    async def stream_response(self, send: Send) -> None:
        await send(
            {"type": "http.response.start", "status": 200, "headers": []}
        )
        chunk = await anext(self.body_iterator)
        data = chunk.encode() if isinstance(chunk, str) else bytes(chunk)
        await send(
            {"type": "http.response.body", "body": data, "more_body": False}
        )


async def partial_body(
    events: list[str], task_bound: bool
) -> AsyncIterator[bytes]:
    with CancelScope() if task_bound else nullcontext():
        try:
            yield b"data"
            yield b"more"
        finally:
            events.append("closed")


async def consume(iterator: AsyncIterator[bytes], events: list[str]) -> None:
    async for item in iterator:
        events.append(item.decode())


async def request(application: FastAPI, path: str, version: str) -> None:
    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": version}
        await application(scope, receive, send)

    async with (
        application.router.lifespan_context(application),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        result = await client.get(path)
    assert result.text == "data"


async def generator_body(state: ContextVar[str]) -> AsyncIterator[bytes]:
    state.set("stream")
    yield b"data"
