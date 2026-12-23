from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_startup_handler_replaces_status_and_keeps_user_responses() -> (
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

    async def handler(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=409)

    async def startup() -> None:
        app.add_exception_handler(StarletteHTTPException, handler)
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        route = next(
            route for route in mount.app.routes if isinstance(route, APIRoute)
        )
        route.responses[418] = {"description": "Custom startup response"}

    app.router.add_event_handler("startup", startup)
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
    assert responses["418"]["description"] == "Custom startup response"


@pytest.mark.asyncio
async def test_startup_handler_replaces_dependency_status() -> None:
    async def dependency() -> None:
        raise HTTPException(404)

    @rest.query
    async def exposed_item(auth: Annotated[None, Depends(dependency)]) -> str:
        return "ok"

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def handler(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=409)

    app.router.add_event_handler(
        "startup",
        lambda: app.add_exception_handler(StarletteHTTPException, handler),
    )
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
async def test_startup_can_edit_an_inferred_response_in_place() -> None:
    @rest.query
    async def exposed_item() -> str:
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def handler(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=409)

    async def startup() -> None:
        app.add_exception_handler(StarletteHTTPException, handler)
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        route = next(
            route for route in mount.app.routes if isinstance(route, APIRoute)
        )
        route.responses[404]["description"] = "Custom missing response"

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    responses = schema["paths"]["/item"]["get"]["responses"]
    assert responses["404"]["description"] == "Custom missing response"
    assert "409" in responses


@pytest.mark.asyncio
async def test_startup_handler_reuses_wildcard_response_model() -> None:
    class ErrorDetails(BaseModel):
        message: str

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
    app.router.responses["4XX"] = {"model": ErrorDetails}

    async def handler(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"message": "missing"}, status_code=404)

    app.router.add_event_handler(
        "startup", lambda: app.add_exception_handler(MissingError, handler)
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    response = schema["paths"]["/item"]["get"]["responses"]["404"]
    assert response["content"]["application/json"]["schema"]["$ref"].endswith(
        "/ErrorDetails"
    )


@pytest.mark.asyncio
async def test_startup_keeps_nested_changes_to_inferred_response() -> None:
    @rest.query
    async def exposed_item() -> str:
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.responses["4XX"] = {
        "description": "Failure",
        "content": {"application/json": {"schema": {"type": "string"}}},
    }

    async def handler(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=409)

    async def startup() -> None:
        app.add_exception_handler(StarletteHTTPException, handler)
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        route = next(
            route for route in mount.app.routes if isinstance(route, APIRoute)
        )
        route.responses[404]["content"]["application/json"]["schema"][
            "type"
        ] = "integer"

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    response = schema["paths"]["/item"]["get"]["responses"]["404"]
    assert (
        response["content"]["application/json"]["schema"]["type"] == "integer"
    )


@pytest.mark.asyncio
async def test_cyclic_response_metadata_does_not_break_http_startup() -> None:
    @rest.query
    async def exposed_item() -> str:
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    recursive: dict[str, object] = {"enum": ["missing"]}
    recursive["recursive"] = recursive
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.responses["4XX"] = {"metadata": recursive}

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 404
