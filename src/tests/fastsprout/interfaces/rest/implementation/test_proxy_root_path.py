from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from starlette.types import Receive, Scope, Send

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@rest.query
async def exposed_health() -> bool:
    return True


class Public(Facade):
    health: Callable[..., Awaitable[bool]] = exposed_health


@pytest.mark.asyncio
@pytest.mark.parametrize("configure_app", [False, True])
async def test_versioned_docs_respect_proxy_root_path(
    configure_app: bool,
) -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    if configure_app:
        app.root_path = "/gateway"
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(
                app=app, root_path="" if configure_app else "/gateway"
            ),
            base_url="http://test",
        ) as client,
    ):
        docs = await client.get("/gateway/api/public/v0/docs")
        schema = await client.get("/gateway/api/public/v0/openapi.json")
        health = await client.get("/gateway/api/public/v0/health")

    assert docs.status_code == 200
    assert "/gateway/api/public/v0/openapi.json" in docs.text
    assert schema.status_code == 200
    assert {"url": "/gateway/api/public/v0"} in schema.json()["servers"]
    assert health.json() is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("outer_mount", "outer_path"),
    [
        ("", ""),
        ("/service", "/service"),
        ("/tenants/{tenant}", "/tenants/acme"),
    ],
)
async def test_parent_fallback_keeps_the_roots_proxy_path(
    outer_mount: str, outer_path: str
) -> None:
    # given
    async def fallback(scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope)
        await JSONResponse(
            {"root_path": scope["root_path"], "path": request.url.path},
            status_code=404,
        )(scope, receive, send)

    api = Rest(prefix="/custom")
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.default = fallback
    outer = FastAPI()
    if outer_mount:
        outer.mount(outer_mount, app)
    root = f"/gateway{outer_path}"

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(
                app=outer if outer_mount else app, root_path="/gateway"
            ),
            base_url="http://test",
        ) as client,
    ):
        native = await client.get(f"{root}/missing")
        version = await client.get(f"{root}/custom/public/v0/missing")

    # then
    assert native.json() == {"root_path": root, "path": f"{root}/missing"}
    assert version.json() == {
        "root_path": root,
        "path": f"{root}/custom/public/v0/missing",
    }
