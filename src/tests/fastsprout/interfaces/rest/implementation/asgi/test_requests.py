from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import (
    BackgroundTasks,
    Cookie,
    FastAPI,
    Header,
    Path,
    Query,
    Request,
)
from fastapi import Depends as FastAPIDepends
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

type TokenHeader = Annotated[str, Header()]
type HeaderValue = TokenHeader
type Positive[T] = Annotated[T, Query(gt=0)]
type SearchLimit = Positive[int]
type Identifier[T] = Annotated[T, Path(alias="id", gt=0)]
type ItemID = Identifier[int]
type RequestAlias = Request
type Incoming = RequestAlias


@pytest.mark.asyncio
async def test_fastapi_exception_handler_applies_to_versioned_actions() -> None:
    # given
    class MissingError(FastSproutError):
        pass

    @rest.query
    async def exposed_item() -> str:
        raise MissingError("item missing")

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    @app.exception_handler(MissingError)
    async def missing(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=404)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/item")

    # then
    assert response.status_code == 404
    assert response.json() == {"detail": "item missing"}


@pytest.mark.asyncio
async def test_fastapi_header_and_query_are_not_turned_into_path_keys() -> None:
    # given
    @rest.query
    async def exposed_token(value: HeaderValue) -> str:
        return value

    @rest.query
    async def exposed_search(limit: SearchLimit) -> int:
        return limit

    @rest.query
    async def exposed_item(item_id: ItemID) -> int:
        return item_id

    @rest.query
    async def exposed_session(session_id: str = Cookie()) -> str:
        return session_id

    class Public(Facade):
        token: Callable[..., Awaitable[str]] = exposed_token

        search: Callable[..., Awaitable[int]] = exposed_search

        item: Callable[..., Awaitable[int]] = exposed_item

        session: Callable[..., Awaitable[str]] = exposed_session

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
        token = await client.get(
            "/api/public/v0/token", headers={"value": "abc"}
        )
        query = await client.get("/api/public/v0/search?limit=2")
        invalid = await client.get("/api/public/v0/search?limit=0")
        item = await client.get("/api/public/v0/item/3")
        invalid_item = await client.get("/api/public/v0/item/0")
        cookie = await client.get(
            "/api/public/v0/session", headers={"cookie": "session_id=abc"}
        )
        paths = (await client.get("/api/public/v0/openapi.json")).json()[
            "paths"
        ]

    # then
    assert token.json() == "abc"
    assert query.json() == 2
    assert invalid.status_code == 422
    assert item.json() == 3
    assert invalid_item.status_code == 422
    assert cookie.json() == "abc"
    assert paths["/token"]["get"]["parameters"][0]["in"] == "header"
    assert paths["/search"]["get"]["parameters"][0]["in"] == "query"
    assert paths["/item/{id}"]["get"]["parameters"][0]["in"] == "path"


@pytest.mark.asyncio
async def test_fastapi_request_response_and_background_tasks() -> None:
    # given
    completed: list[str] = []

    @rest.query
    async def exposed_detail(
        request: Incoming, background_tasks: BackgroundTasks
    ) -> JSONResponse:
        background_tasks.add_task(completed.append, "done")
        return JSONResponse(
            {"path": request.url.path},
            status_code=202,
            headers={"x-source": "action"},
            background=background_tasks,
        )

    class Public(Facade):
        detail: Callable[..., Awaitable[JSONResponse]] = exposed_detail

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
    assert response.status_code == 202
    assert response.headers["x-source"] == "action"
    assert response.json() == {"path": "/api/public/v0/detail"}
    assert completed == ["done"]


@pytest.mark.asyncio
async def test_fastapi_dependency_override_applies_in_versioned_app() -> None:
    # given
    @rest.query
    async def exposed_health() -> bool:
        return True

    class Public(Facade):
        health: Callable[..., Awaitable[bool]] = exposed_health

    async def dependency() -> str:
        return "original"

    async def replacement() -> str:
        return "replacement"

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with app.router.lifespan_context(app):
        mount = next(route for route in app.routes if isinstance(route, Mount))
        version = mount.app
        assert isinstance(version, FastAPI)

        @version.get("/native")
        async def native(value: str = FastAPIDepends(dependency)) -> str:
            return value

        app.dependency_overrides[dependency] = replacement
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/api/public/v0/native")

    # then
    assert response.json() == "replacement"
