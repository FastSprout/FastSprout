from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import Mount

import fastsprout.interfaces.rest.implementation.refresh_docs as refresh_docs
from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class HashOnce:
    calls = 0

    def __hash__(self) -> int:
        self.calls += 1
        if self.calls > 1:
            raise AssertionError("metadata key must not be rehashed")
        return 1


@pytest.mark.asyncio
async def test_custom_response_metadata_is_not_compared_during_startup() -> (
    None
):
    class Metadata:
        def __eq__(self, other: object) -> bool:
            raise AssertionError("metadata must not be compared")

    @rest.query
    async def exposed_item() -> str:
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.responses["4XX"] = {"x-custom": Metadata()}

    async def startup() -> None:
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        route = next(
            route for route in mount.app.routes if isinstance(route, APIRoute)
        )
        route.responses[404]["x-custom"] = Metadata()

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_deep_response_metadata_does_not_break_http_startup() -> None:
    @rest.query
    async def exposed_item() -> str:
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    nested: dict[str, object] = {}
    for _ in range(1200):
        nested = {"nested": nested}
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.responses["4XX"] = {"x-custom": nested}

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_custom_metadata_keys_are_not_rehashed_during_startup() -> None:
    @rest.query
    async def exposed_item() -> str:
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    nested = {HashOnce(): "custom"}
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.responses["4XX"] = {"x-custom": nested}
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 404


def test_response_metadata_comparison_detects_structural_edits() -> None:
    assert refresh_docs.unchanged(
        {"values": [1000]}, refresh_docs.snapshot({"values": [int("1000")]})
    )
    assert not refresh_docs.unchanged(
        {"values": []}, refresh_docs.snapshot({"values": [1]})
    )
    assert not refresh_docs.unchanged(
        {"values": [1]}, refresh_docs.snapshot({"values": [2]})
    )
    assert not refresh_docs.unchanged(
        {"values": [1]}, refresh_docs.snapshot({"values": [1], "extra": 2})
    )
    assert not refresh_docs.unchanged(
        {"values": {}}, refresh_docs.snapshot({"values": []})
    )


@pytest.mark.asyncio
async def test_nested_tuple_edits_are_preserved_after_handler_change() -> None:
    @rest.query
    async def exposed_item() -> str:
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.responses["4XX"] = {"x-data": ({"value": "old"},)}

    async def handler(request: object, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=409)

    async def startup() -> None:
        app.add_exception_handler(StarletteHTTPException, handler)
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        route = next(
            route for route in mount.app.routes if isinstance(route, APIRoute)
        )
        route.responses[404]["x-data"][0]["value"] = "updated"

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    responses = schema["paths"]["/item"]["get"]["responses"]
    assert responses["404"]["x-data"][0]["value"] == "updated"
    assert "409" in responses


@pytest.mark.asyncio
async def test_custom_keys_do_not_keep_an_obsolete_inferred_response() -> None:
    @rest.query
    async def exposed_item() -> str:
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    nested = {HashOnce(): "custom"}
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.responses["4XX"] = {"x-custom": nested}

    async def handler(request: object, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=409)

    async def startup() -> None:
        app.add_exception_handler(StarletteHTTPException, handler)

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/item")
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        route = next(
            route for route in mount.app.routes if isinstance(route, APIRoute)
        )
        assert 404 not in route.responses
        assert 409 in route.responses
    assert response.status_code == 409
