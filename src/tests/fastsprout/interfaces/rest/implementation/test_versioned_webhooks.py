from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.openapi.utils import get_openapi
from httpx import ASGITransport, AsyncClient
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


async def event() -> None:
    pass


def versions(app: FastAPI) -> dict[str, FastAPI]:
    return {
        route.path: route.app
        for route in app.routes
        if isinstance(route, Mount) and isinstance(route.app, FastAPI)
    }


def openapi(app: FastAPI) -> dict[str, Any]:
    if app.version == "2":
        app.webhooks.add_api_route("/local", event, methods=["POST"])
    return get_openapi(
        title=app.title,
        version=app.version,
        routes=app.routes,
        webhooks=app.webhooks.routes,
    )


def make_app(monkeypatch: pytest.MonkeyPatch, custom: bool) -> FastAPI:
    @rest.query
    async def exposed_first() -> None:
        pass

    class First(Facade):
        first: Callable[..., Awaitable[None]] = exposed_first

    @rest.query
    async def exposed_second() -> None:
        pass

    class Second(Facade):
        second: Callable[..., Awaitable[None]] = exposed_second

    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.source_version",
        lambda facade: "1.0" if facade is First else "2.0",
    )
    api = Rest()
    api.include(Module(First), Module(Second))
    app = api.asgi(Boot(api))
    app.webhooks.add_api_route("/shared", event, methods=["POST"])

    if custom:
        app.openapi = partial(openapi, app)

    return app


@pytest.mark.asyncio
@pytest.mark.parametrize("custom", [False, True])
async def test_local_webhooks_do_not_leak_into_other_versions(
    monkeypatch: pytest.MonkeyPatch, custom: bool
) -> None:
    app = make_app(monkeypatch, custom)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        mounted = versions(app)
        if not custom:
            mounted["/api/second/v2"].webhooks.add_api_route(
                "/local", event, methods=["POST"]
            )
        child = (await client.get("/api/second/v2/openapi.json")).json()
        first = (await client.get("/api/first/v1/openapi.json")).json()
        assert set(child["webhooks"]) == {"/shared", "/local"}
        assert set(first["webhooks"]) == {"/shared"}
        assert set(app.openapi()["webhooks"]) == {"/shared"}

        app.webhooks.add_api_route("/later", event, methods=["POST"])
        mounted["/api/first/v1"].openapi_schema = None
        first = (await client.get("/api/first/v1/openapi.json")).json()
        assert set(first["webhooks"]) == {"/shared", "/later"}


@pytest.mark.asyncio
@pytest.mark.parametrize("at_startup", [False, True])
async def test_empty_webhook_router_replacement_updates_registration_options(
    monkeypatch: pytest.MonkeyPatch, at_startup: bool
) -> None:
    app = make_app(monkeypatch, custom=True)
    app.webhooks = APIRouter()

    async def replace() -> None:
        app.webhooks = APIRouter(prefix="/hooks")

    if at_startup:
        app.router.add_event_handler("startup", replace)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        if not at_startup:
            await replace()
        child = (await client.get("/api/second/v2/openapi.json")).json()
        assert set(child["webhooks"]) == {"/hooks/local"}
        assert not app.webhooks.routes
