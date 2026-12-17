from collections.abc import Awaitable, Callable

import pytest
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)
from fastsprout.modular import Facade, Module


def test_empty_collection_excludes_unreachable_status() -> None:
    def action() -> None:
        if []:
            raise HTTPException(418)
        raise HTTPException(404)

    assert declared_http_errors(action) == {404}


def test_renamed_action_keeps_documented_errors() -> None:
    def action() -> None:
        raise HTTPException(418)

    action.__name__ = "renamed"
    assert declared_http_errors(action) == {418}


@pytest.mark.asyncio
async def test_openapi_documents_renamed_action_error() -> None:
    async def action() -> None:
        raise HTTPException(418)

    action.__name__ = "renamed"
    exposed = rest.query(action)

    class Public(Facade):
        item = exposed

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        path, entry = next(iter(schema["paths"].items()))
        response = await client.get(f"/api/public/v0{path}")
    assert response.status_code == 418
    assert "418" in entry["get"]["responses"]


@pytest.mark.asyncio
async def test_openapi_documents_renamed_exception_handler() -> None:
    async def handler(request: Request, error: ValueError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    handler.__name__ = "renamed_handler"

    @rest.query
    async def exposed_item() -> None:
        raise ValueError("conflict")

    class Public(Facade):
        item: Callable[..., Awaitable[None]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.add_exception_handler(ValueError, handler)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        response = await client.get("/api/public/v0/item")
    assert response.status_code == 409
    assert "409" in schema["paths"]["/item"]["get"]["responses"]


def test_empty_for_loop_excludes_unreachable_status() -> None:
    def action() -> None:
        for _ in ():
            raise HTTPException(404)
        else:
            raise HTTPException(409)

    assert declared_http_errors(action) == {409}


@pytest.mark.asyncio
async def test_openapi_omits_errors_in_empty_collections() -> None:
    @rest.query
    async def exposed_item() -> None:
        if [*()]:
            raise HTTPException(418)
        for _ in {**{}}:
            raise HTTPException(421)
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[None]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        response = await client.get("/api/public/v0/item")
    responses = schema["paths"]["/item"]["get"]["responses"]
    assert response.status_code == 404
    assert "404" in responses
    assert not {"418", "421"} & responses.keys()
