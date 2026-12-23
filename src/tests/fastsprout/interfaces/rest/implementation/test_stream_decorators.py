from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import aclosing
from functools import wraps

import pytest
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class NumberSchema(BaseSchema):
    value: int


@pytest.mark.asyncio
async def test_exposed_generator_receives_sent_values() -> None:
    @rest.query
    async def values() -> AsyncGenerator[NumberSchema, NumberSchema]:
        sent = yield NumberSchema(value=1)
        yield sent

    class Public(Facade):
        stream = values

    async with Module(Public) as public:
        async with aclosing(public.stream()) as stream:
            assert (await anext(stream)).value == 1
            assert (await stream.asend(NumberSchema(value=2))).value == 2


def trace_stream(
    events: list[str],
) -> Callable[
    [Callable[[], AsyncIterator[NumberSchema]]],
    Callable[[], AsyncIterator[NumberSchema]],
]:
    def trace(
        function: Callable[[], AsyncIterator[NumberSchema]],
    ) -> Callable[[], AsyncIterator[NumberSchema]]:
        @wraps(function)
        async def wrapped() -> AsyncIterator[NumberSchema]:
            events.append("decorator")
            async for value in function():
                yield value

        return wrapped

    return trace


@pytest.mark.asyncio
async def test_rest_preserves_decorator_wrapping_async_generator_action() -> (
    None
):
    events: list[str] = []

    @trace_stream(events)
    @rest.query
    async def values() -> AsyncIterator[NumberSchema]:
        yield NumberSchema(value=1)

    class Public(Facade):
        values: Callable[[], AsyncIterator[NumberSchema]]

        def __init__(self) -> None:
            self.values = values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/values")

    assert response.content == b'{"value":1}\n'
    assert events == ["decorator"]


@pytest.mark.asyncio
async def test_rest_preserves_decorators_on_static_async_generators() -> None:
    events: list[str] = []

    @rest
    class StreamsService:
        @rest.query
        @staticmethod
        @trace_stream(events)
        async def first() -> AsyncIterator[NumberSchema]:
            yield NumberSchema(value=1)

        @staticmethod
        @trace_stream(events)
        @rest.query
        async def second() -> AsyncIterator[NumberSchema]:
            yield NumberSchema(value=2)

    class Public(Facade):
        streams: StreamsService

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        first = await client.get("/api/public/v0/streams/first")
        second = await client.get("/api/public/v0/streams/second")

    assert first.content == b'{"value":1}\n'
    assert second.content == b'{"value":2}\n'
    assert events == ["decorator", "decorator"]
