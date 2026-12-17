from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import pytest
from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    WebSocket,
    WebSocketException,
)
from fastapi.testclient import TestClient
from starlette.background import BackgroundTask
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount
from starlette.types import Receive, Scope, Send
from starlette.websockets import WebSocketDisconnect

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


def fail_after_response() -> None:
    raise RuntimeError("fallback background failed")


async def fallback(scope: Scope, receive: Receive, send: Send) -> None:
    scope["fallback_marker"] = "from fallback"
    scope["endpoint"] = fallback
    if scope["type"] == "websocket":
        raise WebSocketException(code=4004)
    if scope["path"].endswith("/crash"):
        raise RuntimeError("fallback failed")
    if scope["path"].endswith("/sent"):
        await JSONResponse(
            {"sent": True}, background=BackgroundTask(fail_after_response)
        )(scope, receive, send)
    raise HTTPException(418)


async def pass_through(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    return await call_next(request)


async def catch_errors(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    try:
        return await call_next(request)
    except Exception:
        return JSONResponse({"middleware_error": True}, status_code=502)


@rest.get("/active")
async def check_active() -> bool:
    return True


class Public(Facade):
    active: Callable[[], Awaitable[bool]] = check_active


def version_error(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"version_error": True}, status_code=409)


async def async_version_error(
    request: Request, error: Exception
) -> JSONResponse:
    return version_error(request, error)


async def version_close(socket: WebSocket, error: WebSocketException) -> None:
    await socket.close(4009)


def fallback_app(
    *, local: bool, async_handler: bool = False, catch: bool = False
) -> FastAPI:
    async def root_error(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse(
            {
                "root_app": request.app is app,
                "root_path": request.scope["root_path"],
                "marker": request.scope.get("fallback_marker"),
                "fallback_endpoint": request.scope.get("endpoint") is fallback,
            },
            status_code=418 if isinstance(error, HTTPException) else 503,
        )

    async def root_close(socket: WebSocket, error: WebSocketException) -> None:
        await socket.close(error.code if socket.app is app else 4000)

    @asynccontextmanager
    async def startup(application: FastAPI) -> AsyncIterator[None]:
        child = next(
            route.app
            for route in application.routes
            if isinstance(route, Mount)
        )
        assert isinstance(child, FastAPI)
        child.middleware("http")(catch_errors if catch else pass_through)
        child.add_exception_handler(418, version_error)
        child.add_exception_handler(
            Exception, async_version_error if async_handler else version_error
        )
        child.add_exception_handler(WebSocketException, version_close)
        if local:
            child.router.default = fallback
        yield

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api), factory=lambda app: app(lifespan=startup))
    app.router.default = fallback
    app.add_exception_handler(418, root_error)
    app.add_exception_handler(Exception, root_error)
    app.add_exception_handler(WebSocketException, root_close)
    return app


@pytest.mark.parametrize("local", [False, True])
@pytest.mark.parametrize(
    ("path", "status", "async_handler"),
    [("/miss", 418, False), ("/crash", 503, False), ("/crash", 503, True)],
)
def test_fallback_http_errors_use_the_owning_application(
    local: bool, path: str, status: int, async_handler: bool
) -> None:
    # given
    app = fallback_app(local=local, async_handler=async_handler)

    # when
    with TestClient(
        app, root_path="/proxy", raise_server_exceptions=False
    ) as client:
        root = client.get(f"/proxy{path}")
        version = client.get(f"/proxy/api/public/v0{path}")

    # then
    assert root.status_code == status
    assert root.json() == {
        "root_app": True,
        "root_path": "/proxy",
        "marker": "from fallback",
        "fallback_endpoint": True,
    }
    assert version.status_code == (409 if local else status)
    assert version.json() == ({"version_error": True} if local else root.json())


@pytest.mark.parametrize("local", [False, True])
def test_version_middleware_cannot_replace_a_root_fallback_error(
    local: bool,
) -> None:
    # given
    app = fallback_app(local=local, catch=True)

    # when
    with TestClient(app, raise_server_exceptions=False) as client:
        native = client.get("/crash")
        version = client.get("/api/public/v0/crash")

    # then
    assert native.status_code == 503
    assert version.status_code == (502 if local else 503)
    assert version.json() == (
        {"middleware_error": True} if local else native.json()
    )


def test_root_fallback_keeps_response_on_background_error() -> None:
    # given
    app = fallback_app(local=False, catch=True)

    # when
    with TestClient(app, raise_server_exceptions=False) as client:
        native = client.get("/sent")
        version = client.get("/api/public/v0/sent")

    # then
    assert native.status_code == version.status_code == 200
    assert native.json() == version.json() == {"sent": True}


@pytest.mark.parametrize("local", [False, True])
def test_fallback_websocket_errors_use_the_owning_application(
    local: bool,
) -> None:
    # given
    app = fallback_app(local=local)

    # when
    with TestClient(app) as client, pytest.raises(WebSocketDisconnect) as error:
        with client.websocket_connect("/api/public/v0/miss"):
            pass

    # then
    assert error.value.code == (4009 if local else 4004)
