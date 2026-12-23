from collections.abc import AsyncIterator
from functools import partial
from typing import Annotated

import pytest
from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    WebSocket,
    WebSocketException,
)
from fastapi.testclient import TestClient
from starlette.responses import JSONResponse
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest import (
    WebSocketException as FrameworkWebSocketException,
)
from fastsprout.modular import Facade, Module


async def resource(events: list[str]) -> AsyncIterator[None]:
    try:
        yield
    except WebSocketException:
        events.append("error")
        raise
    finally:
        events.append("closed")


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("accepted", [False, True])
def test_fastsprout_websocket_exception(native: bool, accepted: bool) -> None:
    # given
    error = FrameworkWebSocketException(code=1008, reason="policy")

    async def handle_chat(websocket: WebSocket) -> None:
        if accepted:
            await websocket.accept()
        raise error

    class Public(Facade):
        chat = rest.websocket("/chat")(handle_chat)

    api = Rest()
    api.include(Module(Public))
    app = FastAPI() if native else api.asgi(Boot(api))
    if native:
        app.websocket("/chat")(handle_chat)
    # when
    path = "/chat" if native else "/api/public/v0/chat"
    with (
        TestClient(app) as client,
        pytest.raises(WebSocketDisconnect) as closed,
    ):
        with client.websocket_connect(path) as websocket:
            websocket.receive_text()

    # then
    assert isinstance(error, FastSproutError)
    assert isinstance(error, WebSocketException)
    assert closed.value.code == 1008
    assert closed.value.reason == "policy"


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("accepted", [False, True])
def test_websocket_handler_and_dependency_cleanup(
    native: bool, accepted: bool
) -> None:
    events: list[str] = []

    async def handle_chat(
        websocket: WebSocket,
        value: Annotated[None, Depends(partial(resource, events))],
    ) -> None:
        assert value is None
        if accepted:
            await websocket.accept()
        raise FrameworkWebSocketException(code=1008)

    class Public(Facade):
        chat = rest.websocket("/chat")(handle_chat)

    api = Rest()
    api.include(Module(Public))
    app = FastAPI() if native else api.asgi(Boot(api))
    if native:
        app.websocket("/chat")(handle_chat)

    async def custom_handler(websocket: WebSocket, error: Exception) -> None:
        assert isinstance(error, WebSocketException)
        await websocket.close(code=4003, reason="denied")

    app.add_exception_handler(WebSocketException, custom_handler)
    path = "/chat" if native else "/api/public/v0/chat"
    with TestClient(app) as client, pytest.raises(WebSocketDisconnect) as error:
        with client.websocket_connect(path) as websocket:
            websocket.receive_text()
    assert error.value.code == 4003
    assert error.value.reason == "denied"
    assert events == ["error", "closed"]


@pytest.mark.parametrize("native", [False, True])
def test_websocket_handler_registered_during_startup(native: bool) -> None:
    async def handle_chat(websocket: WebSocket) -> None:
        raise WebSocketException(code=1008)

    class Public(Facade):
        chat = rest.websocket("/chat")(handle_chat)

    api = Rest()
    api.include(Module(Public))
    app = FastAPI() if native else api.asgi(Boot(api))
    if native:
        app.websocket("/chat")(handle_chat)

    async def custom_handler(websocket: WebSocket, error: Exception) -> None:
        await websocket.close(code=4003)

    async def startup() -> None:
        app.add_exception_handler(WebSocketException, custom_handler)

    app.router.add_event_handler("startup", startup)
    path = "/chat" if native else "/api/public/v0/chat"
    with TestClient(app) as client, pytest.raises(WebSocketDisconnect) as error:
        with client.websocket_connect(path):
            pass
    assert error.value.code == 1008


@pytest.mark.parametrize("native", [False, True])
def test_http_handler_registered_during_startup(native: bool) -> None:
    async def item() -> None:
        raise HTTPException(418, "original")

    class Public(Facade):
        get_item = rest.get("/item")(item)

    api = Rest()
    api.include(Module(Public))
    app = FastAPI() if native else api.asgi(Boot(api))
    if native:
        app.get("/item")(item)

    async def custom_handler(request: object, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": "custom"}, status_code=409)

    app.router.add_event_handler(
        "startup",
        lambda: app.add_exception_handler(HTTPException, custom_handler),
    )
    path = "/item" if native else "/api/public/v0/item"
    with TestClient(app) as client:
        response = client.get(path)

    assert response.status_code == 418
    assert response.json() == {"detail": "original"}


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("dependency", [False, True])
def test_websocket_http_denial(native: bool, dependency: bool) -> None:
    async def authorize() -> None:
        if dependency:
            raise HTTPException(
                401, "denied", headers={"WWW-Authenticate": "Bearer"}
            )

    async def handle_chat(
        websocket: WebSocket, value: Annotated[None, Depends(authorize)]
    ) -> None:
        assert value is None
        await websocket.send_denial_response(
            JSONResponse(
                {"detail": "denied"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
        )

    class Public(Facade):
        chat = rest.websocket("/chat")(handle_chat)

    api = Rest()
    api.include(Module(Public))
    app = FastAPI() if native else api.asgi(Boot(api))
    if native:
        app.websocket("/chat")(handle_chat)
    path = "/chat" if native else "/api/public/v0/chat"

    with (
        TestClient(app) as client,
        pytest.raises(WebSocketDenialResponse) as error,
    ):
        with client.websocket_connect(path):
            pass
    assert error.value.status_code == 401
    assert error.value.json() == {"detail": "denied"}
    assert error.value.headers["WWW-Authenticate"] == "Bearer"
