from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated, Literal

import pytest
from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    Request,
    Response,
)
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.core import Depends as ActionDepends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.asyncio
@pytest.mark.parametrize("scope", ["function", "request"])
async def test_fastapi_request_dependency_and_background_task_lifetime(
    scope: Literal["function", "request"],
) -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[str]:
        events.append("open")
        try:
            yield "resource"
        finally:
            events.append("close")

    @rest.query
    async def exposed_detail(
        background: BackgroundTasks,
        value: Annotated[str, Depends(resource, scope=scope)],
    ) -> dict[str, str]:
        events.append("action")
        background.add_task(events.append, "background")
        return {"value": value}

    class Public(Facade):
        detail: Callable[..., Awaitable[dict[str, str]]] = exposed_detail

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    @app.middleware("http")
    async def add_header(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["x-middleware"] = "active"
        return response

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/detail")

    assert response.json() == {"value": "resource"}
    assert response.headers["x-middleware"] == "active"
    assert events == (
        ["open", "action", "background", "close"]
        if scope == "request"
        else ["open", "action", "close", "background"]
    )


@pytest.mark.asyncio
async def test_action_dependency_outlives_background_task() -> None:
    # given
    events: list[str] = []

    async def resource() -> AsyncIterator[str]:
        events.append("open")
        try:
            yield "resource"
        finally:
            events.append("close")

    @rest.query
    async def exposed_detail(
        background: BackgroundTasks,
        value: str = ActionDepends(resource),
    ) -> dict[str, str]:
        background.add_task(events.append, value)
        return {"value": value}

    class Public(Facade):
        detail: Callable[..., Awaitable[dict[str, str]]] = exposed_detail

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/detail")

    # then
    assert response.json() == {"value": "resource"}
    assert events == ["open", "resource", "close"]


@pytest.mark.asyncio
@pytest.mark.parametrize("scope", ["function", "request"])
async def test_fastapi_dependency_scope_controls_stream_lifetime(
    scope: Literal["function", "request"],
) -> None:
    events: list[str] = []

    class ValueSchema(BaseSchema):
        value: str

    async def resource() -> AsyncIterator[ValueSchema]:
        events.append("open")
        try:
            yield ValueSchema(value="resource")
        finally:
            events.append("close")

    async def values(
        value: Annotated[ValueSchema, Depends(resource, scope=scope)],
    ) -> AsyncIterator[ValueSchema]:
        events.append("stream")
        yield value

    native = FastAPI()
    native.get("/values")(values)
    exposed_values = rest.query(values)

    class Public(Facade):
        values: Callable[..., AsyncIterator[ValueSchema]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async with TestRest(native) as client:
        native_response = await client.get("/values")
    native_events = events.copy()
    events.clear()

    async with TestRest(app) as client:
        response = await client.get("/api/public/v0/values")

    assert response.status_code == native_response.status_code == 200
    assert response.content == native_response.content
    expected = (
        ["open", "close", "stream"]
        if scope == "function"
        else ["open", "stream", "close"]
    )
    assert events == native_events == expected
