from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI, HTTPException, status
from httpx import ASGITransport, AsyncClient
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@rest.query
async def read_item(item_id: int) -> str:
    if item_id == 1:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )
    raise RuntimeError("private internal detail")


@rest.query
async def fail_action() -> None:
    raise RuntimeError("developer debug message")


class ItemPublic(Facade):
    item: Callable[[int], Awaitable[str]] = read_item


class Public(Facade):
    fail: Callable[[], Awaitable[None]] = fail_action


@pytest.mark.asyncio
async def test_native_http_errors_and_unhandled_error_documentation() -> None:
    api = Rest()
    api.include(Module(ItemPublic))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        missing = await client.get("/api/item-public/v0/item/1")
        failure = await client.get("/api/item-public/v0/item/2")
        schema = (await client.get("/api/item-public/v0/openapi.json")).json()

    assert missing.status_code == 404
    assert missing.json() == {"detail": "Item not found"}
    assert failure.status_code == 500
    assert "private internal detail" not in failure.text
    assert (
        schema["paths"]["/item/{item_id}"]["get"]["responses"]["500"][
            "description"
        ]
        == "Internal Server Error"
    )


@pytest.mark.asyncio
async def test_fastapi_debug_mode_applies_to_versioned_actions() -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.debug = True

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        response = await client.get("/api/public/v0/fail")

    assert response.status_code == 500
    assert "developer debug message" in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("debug", [True, False])
async def test_debug_configuration_changed_during_startup(debug: bool) -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.debug = not debug

    async def startup() -> None:
        app.debug = debug

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        response = await client.get("/api/public/v0/fail")

    assert response.status_code == 500
    assert ("developer debug message" in response.text) is debug


@pytest.mark.asyncio
async def test_custom_serve_can_enable_debug_before_first_request() -> None:
    async def serve(app: FastAPI) -> None:
        app.debug = True
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client:
            response = await client.get("/api/public/v0/fail")
        assert response.status_code == 500
        assert "developer debug message" in response.text

    api = Rest(serve=serve)
    api.include(Module(Public))
    await Boot(api).run()


@pytest.mark.asyncio
async def test_versioned_app_keeps_distinct_debug_setting() -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def startup() -> None:
        mounted = next(
            route for route in app.routes if isinstance(route, Mount)
        )
        assert isinstance(mounted.app, FastAPI)
        mounted.app.debug = True

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        response = await client.get("/api/public/v0/fail")
    assert response.status_code == 500
    assert "developer debug message" in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("local_debug", [False, True])
async def test_explicit_debug_is_not_overridden_by_parent(
    local_debug: bool,
) -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.debug = local_debug

    async def startup() -> None:
        mounted = next(
            route for route in app.routes if isinstance(route, Mount)
        )
        assert isinstance(mounted.app, FastAPI)
        mounted.app.debug = local_debug
        app.debug = not local_debug

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        response = await client.get("/api/public/v0/fail")
    assert response.status_code == 500
    assert ("developer debug message" in response.text) is local_debug
