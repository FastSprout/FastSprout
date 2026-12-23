from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI, Request, WebSocket
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from starlette.datastructures import State
from starlette.responses import JSONResponse
from starlette.routing import Mount
from starlette.types import Receive, Scope, Send
from starlette.websockets import WebSocketDisconnect

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@rest.query
async def read_detail() -> str:
    return "ok"


@rest.query
async def read_state(request: Request) -> str:
    return request.app.state.name


class Public(Facade):
    detail: Callable[[], Awaitable[str]] = read_detail


class StatePublic(Facade):
    detail: Callable[[Request], Awaitable[str]] = read_state


@pytest.mark.asyncio
async def test_versioned_router_uses_fastapi_default_handler() -> None:
    async def fallback(scope: Scope, receive: Receive, send: Send) -> None:
        assert Request(scope).app is app
        await JSONResponse({"error": "custom missing"}, status_code=418)(
            scope, receive, send
        )

    async def updated(scope: Scope, receive: Receive, send: Send) -> None:
        assert Request(scope).app is app
        await JSONResponse({"error": "updated"}, status_code=421)(
            scope, receive, send
        )

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.default = fallback
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        native = await client.get("/missing")
        versioned = await client.get("/api/public/v0/missing")
        app.router.default = updated
        native_updated = await client.get("/missing")
        versioned_updated = await client.get("/api/public/v0/missing")

    assert versioned.status_code == native.status_code == 418
    assert versioned.json() == native.json() == {"error": "custom missing"}
    assert versioned_updated.status_code == native_updated.status_code == 421
    assert (
        versioned_updated.json()
        == native_updated.json()
        == {"error": "updated"}
    )


def assert_websocket_defaults(client: TestClient, code: int) -> None:
    for path in ("/missing", "/api/chat-public/v0/missing"):
        with pytest.raises(WebSocketDisconnect) as error:
            with client.websocket_connect(path):
                pass
        assert error.value.code == code


def test_versioned_router_uses_fastapi_websocket_default_handler() -> None:
    async def fallback(scope: Scope, receive: Receive, send: Send) -> None:
        assert scope["type"] == "websocket"
        assert scope["app"] is app
        await receive()
        await send({"type": "websocket.close", "code": 4004})

    async def updated(scope: Scope, receive: Receive, send: Send) -> None:
        assert scope["type"] == "websocket"
        assert scope["app"] is app
        await receive()
        await send({"type": "websocket.close", "code": 4005})

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.default = fallback
    with TestClient(app) as client:
        for handler, code in ((fallback, 4004), (updated, 4005)):
            app.router.default = handler
            assert_websocket_defaults(client, code)


@pytest.mark.asyncio
async def test_versioned_app_works_without_fastapi_extra_attribute() -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    if hasattr(app, "extra"):
        delattr(app, "extra")
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/detail")

    assert response.json() == "ok"


@pytest.mark.asyncio
async def test_versioned_action_uses_fastapi_application_state() -> None:
    # given
    @rest.query
    async def visit(request: Request) -> str:
        request.app.state.visited = True
        request.app.extra["visited"] = True
        return f"{request.app.state.name}:{request.app.extra['name']}"

    class VisitPublic(Facade):
        detail: Callable[[Request], Awaitable[str]] = visit

    api = Rest()
    api.include(Module(VisitPublic))
    app = api.asgi(Boot(api))
    app.state.name = "catalog"
    if not hasattr(app, "extra"):
        app.extra = {}
    app.extra["name"] = "catalog"

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/visit-public/v0/detail")

    # then
    assert response.json() == "catalog:catalog"
    assert app.state.visited is True
    assert app.extra["visited"] is True


def test_websocket_uses_fastapi_application_state() -> None:
    # given
    @rest.websocket("/chat")
    async def handle_chat(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.send_text(
            f"{websocket.app.state.name}:{websocket.app.extra['name']}"
        )
        await websocket.close()

    class ChatPublic(Facade):
        chat: Callable[[WebSocket], Awaitable[None]] = handle_chat

    api = Rest()
    api.include(Module(ChatPublic))
    app = api.asgi(Boot(api))
    app.state.name = "catalog"
    if not hasattr(app, "extra"):
        app.extra = {}
    app.extra["name"] = "catalog"

    # when
    with TestClient(app) as client:
        with client.websocket_connect("/api/chat-public/v0/chat") as websocket:
            message = websocket.receive_text()
        app.state = State({"name": "replacement"})
        app.extra = {"name": "new"}
        with client.websocket_connect("/api/chat-public/v0/chat") as websocket:
            replacement = websocket.receive_text()

    # then
    assert message == "catalog:catalog"
    assert replacement == "replacement:new"


@pytest.mark.asyncio
async def test_replacing_application_state_is_visible_to_actions() -> None:
    api = Rest()
    api.include(Module(StatePublic))
    app = api.asgi(Boot(api))
    app.state.name = "initial"

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        assert (
            await client.get("/api/state-public/v0/detail")
        ).json() == "initial"
        app.state = State({"name": "replacement"})
        assert (
            await client.get("/api/state-public/v0/detail")
        ).json() == "replacement"


@pytest.mark.asyncio
async def test_versioned_app_can_override_its_application_state() -> None:
    api = Rest()
    api.include(Module(StatePublic))
    app = api.asgi(Boot(api))
    app.state.name = "parent"
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        mount.app.state = State({"name": "version"})
        app.state = State({"name": "replacement"})
        assert (
            await client.get("/api/state-public/v0/detail")
        ).json() == "version"


@pytest.mark.asyncio
@pytest.mark.parametrize("override", [False, True])
async def test_custom_openapi_uses_selected_application_state_and_extra(
    override: bool,
) -> None:
    # given
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.state.name = "root"
    app.extra = {"label": "root"}

    def schema_for(current: FastAPI) -> dict[str, object]:
        schema = FastAPI.openapi(current)
        schema["x-settings"] = [current.state.name, current.extra["label"]]
        current.state = State({"name": "updated"})
        current.extra = {"label": "updated"}
        return schema

    app.openapi = lambda: schema_for(app)
    initial = "version" if override else "root"
    native = FastAPI()
    native.state.name = initial
    native.extra = {"label": initial}

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        mount = next(route for route in app.routes if isinstance(route, Mount))
        version = mount.app
        assert isinstance(version, FastAPI)
        if override:
            version.state = State({"name": initial})
            version.extra = {"label": initial}
        response = await client.get("/api/public/v0/openapi.json")
        reference = schema_for(native)

    # then
    assert response.status_code == 200
    assert response.json()["x-settings"] == reference["x-settings"]
    assert version.state.name == native.state.name == "updated"
    assert version.extra == native.extra == {"label": "updated"}
    assert app.state.name == "root"
    assert app.extra == {"label": "root"}
