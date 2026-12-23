from asyncio import gather
from collections.abc import AsyncIterator, Awaitable, Callable

import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, StreamingResponseSchema, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.asyncio
@pytest.mark.parametrize("closeable", [False, True])
async def test_reusable_stream_response_matches_native_fastapi(
    closeable: bool,
) -> None:
    # given
    class Body:
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield b"items"

    closed: list[bool] = []

    class CloseableBody(Body):
        async def aclose(self) -> None:
            closed.append(True)

    native_response = StreamingResponse(Body())
    generated_response = StreamingResponseSchema(
        CloseableBody() if closeable else Body()
    )
    native = FastAPI()

    @native.get("/items")
    async def items() -> StreamingResponse:
        return native_response

    @rest.query
    async def exposed_items() -> StreamingResponseSchema:
        return generated_response

    class Public(Facade):
        items: Callable[..., Awaitable[StreamingResponseSchema]] = exposed_items

    api = Rest()
    api.include(Module(Public))

    # when
    async with (
        TestRest(native) as reference,
        TestRest(api.asgi(Boot(api))) as client,
    ):
        expected = [(await reference.get("/items")).content for _ in range(2)]
        first = await client.get("/api/public/v0/items")
        repeated = await gather(
            *(client.get("/api/public/v0/items") for _ in range(2))
        )
        actual = [first.content, *(response.content for response in repeated)]
        reused_outside_scope = [
            item async for item in generated_response.body_iterator
        ]

    # then
    assert expected == reused_outside_scope * 2 == [b"items", b"items"]
    assert actual == expected + reused_outside_scope
    assert len(closed) == (3 if closeable else 0)
