"""Keep service resources alive through native HTTP responses."""

import asyncio
import sys
from collections.abc import AsyncIterator, Callable
from contextlib import nullcontext

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.requests import ClientDisconnect
from starlette.types import Message, Receive, Scope, Send

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import (
    BackgroundTasks,
    PlainTextResponseSchema,
    Request,
    Rest,
    StreamingResponseSchema,
    rest,
)
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


async def stream_body(
    value: Callable[[], list[str]],
    events: list[str],
    failure: FastSproutError,
    fail: bool,
) -> AsyncIterator[str]:
    events.append(f"body:{value()[0]}")
    if fail:
        raise failure
    yield value()[0]


def background_task(
    value: Callable[[], list[str]],
    events: list[str],
    failure: FastSproutError,
    fail: bool,
) -> None:
    events.append(f"background:{value()[0]}")
    if fail:
        raise failure


@pytest.fixture
def response_fields() -> tuple[
    Rest, list[str], list[BaseException | None], FastSproutError
]:
    events: list[str] = []
    errors: list[BaseException | None] = []
    failure = FastSproutError("response failed")

    async def resource() -> AsyncIterator[list[str]]:
        value = ["open"]
        events.append("open")
        try:
            yield value
        finally:
            errors.append(sys.exception())
            value.clear()
            events.append("close")

    class PriceSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        state = Depends(resource)

        @rest.query
        async def stream(self, fail: bool = False) -> StreamingResponseSchema:
            return StreamingResponseSchema(
                stream_body(lambda: self.state, events, failure, fail)
            )

        @rest.query
        async def background(
            self, tasks: BackgroundTasks, fail: bool = False
        ) -> PlainTextResponseSchema:
            tasks.add_task(
                background_task, lambda: self.state, events, failure, fail
            )
            return PlainTextResponseSchema("ok")

        @rest.query
        async def json_result(
            self, tasks: BackgroundTasks, fail: bool = False
        ) -> PriceSchema:
            tasks.add_task(
                background_task, lambda: self.state, events, failure, fail
            )
            return PriceSchema(value=self.state[0])

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))
    return api, events, errors, failure


@pytest.mark.parametrize("fail", [False, True])
async def test_response_body_keeps_service_field(
    response_fields: tuple[
        Rest, list[str], list[BaseException | None], FastSproutError
    ],
    fail: bool,
) -> None:
    # given
    api, events, errors, failure = response_fields

    # when
    response = None
    async with TestRest(api.asgi(Boot(api))) as client:
        with pytest.raises(FastSproutError) if fail else nullcontext():
            response = await client.get(
                "/api/catalog/v0/prices/stream",
                params={"fail": str(fail).lower()},
            )

    # then
    assert (response is None) is fail
    if response is not None:
        assert response.text == "open"
    assert events == ["open", "body:open", "close"]
    assert errors == [failure if fail else None]


async def test_response_disconnect_closes_service_field(
    response_fields: tuple[
        Rest, list[str], list[BaseException | None], FastSproutError
    ],
) -> None:
    # given
    api, events, errors, _ = response_fields
    app = api.asgi(Boot(api))

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        async def disconnect(message: Message) -> None:
            if message["type"] == "http.response.body" and message.get(
                "more_body"
            ):
                raise OSError("client disconnected")
            await send(message)

        scope["asgi"] = {"version": "3.0", "spec_version": "2.4"}
        await app(scope, receive, disconnect)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        with pytest.raises(ClientDisconnect):
            await client.get("/api/catalog/v0/prices/stream")

    # then
    assert events == ["open", "body:open", "close"]
    assert len(errors) == 1
    assert isinstance(errors[0], ClientDisconnect)


@pytest.mark.parametrize("path", ["background", "json-result"])
@pytest.mark.parametrize("fail", [False, True])
async def test_response_background_keeps_service_field(
    response_fields: tuple[
        Rest, list[str], list[BaseException | None], FastSproutError
    ],
    path: str,
    fail: bool,
) -> None:
    # given
    api, events, errors, failure = response_fields

    # when
    response = None
    async with TestRest(api.asgi(Boot(api))) as client:
        with pytest.raises(FastSproutError) if fail else nullcontext():
            response = await client.get(
                f"/api/catalog/v0/prices/{path}",
                params={"fail": str(fail).lower()},
            )

    # then
    assert (response is None) is fail
    assert events == ["open", "background:open", "close"]
    assert errors == [failure if fail else None]


async def test_nested_service_closes_before_fieldless_outer_action() -> None:
    # given
    events: list[str] = []

    async def resource() -> AsyncIterator[str]:
        events.append("open")
        try:
            yield "value"
        finally:
            events.append("close")

    class ValueSchema(BaseSchema):
        value: str

    @rest
    class InnerService:
        state = Depends(resource)

        @action
        async def read(self) -> ValueSchema:
            return ValueSchema(value=self.state)

    @rest
    class OuterService:
        def __init__(self) -> None:
            self.inner = InnerService()

        @rest.query
        async def read(self) -> ValueSchema:
            result = await self.inner.read()
            events.append("outer")
            return result

    class Catalog(Facade):
        outer: OuterService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/outer")

    # then
    assert response.json() == {"value": "value"}
    assert events == ["open", "close", "outer"]


async def test_concurrent_background_tasks_keep_their_own_field() -> None:
    # given
    gate = asyncio.Barrier(2)
    seen: list[tuple[int, int]] = []
    closed: list[int] = []

    async def resource(request: Request) -> AsyncIterator[int]:
        value = int(request.headers["x-value"])
        try:
            yield value
        finally:
            closed.append(value)

    class ValueSchema(BaseSchema):
        value: int

    @rest
    class PricesService:
        state = Depends(resource)

        @rest.query
        async def values(self, tasks: BackgroundTasks) -> ValueSchema:
            value = self.state

            async def background() -> None:
                await asyncio.wait_for(gate.wait(), timeout=2)
                seen.append((value, self.state))

            tasks.add_task(background)
            return ValueSchema(value=value)

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        responses = await asyncio.gather(
            client.get("/api/catalog/v0/prices", headers={"x-value": "1"}),
            client.get("/api/catalog/v0/prices", headers={"x-value": "2"}),
        )

    # then
    assert {response.json()["value"] for response in responses} == {1, 2}
    assert sorted(seen) == [(1, 1), (2, 2)]
    assert sorted(closed) == [1, 2]
