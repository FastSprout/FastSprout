from collections.abc import Awaitable, Callable

import pytest
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from starlette.exceptions import HTTPException as StarletteHTTPException

import fastsprout.interfaces.rest.implementation.handler_docs as handler_docs
from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

from .. import finally_cases


@pytest.mark.asyncio
async def test_documents_status_changed_by_native_http_exception_handler() -> (
    None
):
    @rest.query
    async def exposed_item() -> str:
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=409)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        response = await client.get("/api/public/v0/item")

    responses = schema["paths"]["/item"]["get"]["responses"]
    assert response.status_code == 409
    assert "409" in responses
    assert "404" not in responses


@pytest.mark.asyncio
async def test_status_handler_takes_precedence_over_exception_handler() -> None:
    @rest.query
    async def exposed_item() -> str:
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=409)

    @app.exception_handler(404)
    async def missing(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=410)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        response = await client.get("/api/public/v0/item")

    responses = schema["paths"]["/item"]["get"]["responses"]
    assert response.status_code == 410
    assert "410" in responses
    assert "404" not in responses
    assert "409" not in responses


@pytest.mark.asyncio
async def test_documents_conditional_handler_responses() -> None:
    class MissingError(Exception):
        pass

    @rest.query
    async def exposed_item(archived: bool = False) -> str:
        raise MissingError(archived)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    @app.exception_handler(MissingError)
    async def missing(request: Request, error: Exception) -> JSONResponse:
        if error.args[0]:
            return JSONResponse({}, status_code=410)
        return JSONResponse({}, status_code=404)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        missing_response = await client.get("/api/public/v0/item")
        archived_response = await client.get(
            "/api/public/v0/item?archived=true"
        )

    responses = schema["paths"]["/item"]["get"]["responses"]
    assert [missing_response.status_code, archived_response.status_code] == [
        404,
        410,
    ]
    assert {"404", "410"} <= responses.keys()


def test_ignores_nested_and_unreachable_handler_returns() -> None:
    async def handler(request: Request, error: Exception) -> JSONResponse:
        async def nested() -> JSONResponse:
            return JSONResponse({}, status_code=418)

        if False:
            return JSONResponse({}, status_code=410)
        return JSONResponse({}, status_code=404)

    assert handler_docs.handler_statuses(handler) == {404}


def test_handler_return_in_finally_overrides_try() -> None:
    handler = finally_cases()["handler"]
    assert handler_docs.handler_statuses(handler) == {410}


@pytest.mark.asyncio
async def test_documents_handler_registered_during_native_startup() -> None:
    class MissingError(Exception):
        pass

    @rest.query
    async def exposed_item() -> str:
        raise MissingError()

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def missing(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=404)

    async def startup() -> None:
        app.add_exception_handler(MissingError, missing)

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 404
    assert "404" in schema["paths"]["/item"]["get"]["responses"]
