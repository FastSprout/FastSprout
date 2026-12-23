"""Keep enclosing service authorization on nested routes."""

import pytest
from fastapi import WebSocketException
from starlette.websockets import WebSocketDisconnect

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import (
    HTTPException,
    Request,
    Rest,
    WebSocket,
    rest,
)
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestClient


def authorize(
    value: str | None,
    name: str,
    calls: list[str],
    error: HTTPException | WebSocketException,
) -> None:
    calls.append(name)
    if value != "ok":
        raise error


@pytest.mark.parametrize("empty", [True, False])
def test_nested_http_authorization(empty: bool) -> None:
    calls: list[str] = []

    def outer(request: Request) -> None:
        authorize(
            request.headers.get("outer"), "outer", calls, HTTPException(401)
        )

    def inner(request: Request) -> None:
        authorize(
            request.headers.get("inner"), "inner", calls, HTTPException(403)
        )

    class ValueSchema(BaseSchema):
        value: str

    @rest(dependencies=[Depends(inner, use_cache=False)])
    class InnerService:
        @rest.query(dependencies=[] if empty else None)
        async def list(self) -> ValueSchema:
            calls.append("action")
            return ValueSchema(value="ok")

    @rest(dependencies=[Depends(outer, use_cache=False)])
    class OuterService:
        inner: InnerService = Depends()

    class Catalog(Facade):
        outer: OuterService

    api = Rest()
    api.include(Module(Catalog))
    path = "/api/catalog/v0/outer/inner/list"
    with TestClient(api.asgi(Boot(api))) as client:
        denied_outer = client.get(path)
        denied_inner = client.get(path, headers={"outer": "ok"})
        allowed = client.get(path, headers={"outer": "ok", "inner": "ok"})

    assert [denied_outer.status_code, denied_inner.status_code] == [401, 403]
    assert allowed.json() == {"value": "ok"}
    assert calls == ["outer", "outer", "inner", "outer", "inner", "action"]


@pytest.mark.parametrize("empty", [True, False])
def test_nested_websocket_authorization(empty: bool) -> None:
    calls: list[str] = []

    def outer(socket: WebSocket) -> None:
        authorize(
            socket.headers.get("outer"),
            "outer",
            calls,
            WebSocketException(1008),
        )

    def inner(socket: WebSocket) -> None:
        authorize(
            socket.headers.get("inner"),
            "inner",
            calls,
            WebSocketException(1008),
        )

    @rest(dependencies=[Depends(inner, use_cache=False)])
    class InnerService:
        @rest.websocket(dependencies=[] if empty else None)
        async def chat(self, socket: WebSocket) -> None:
            calls.append("action")
            await socket.accept()
            await socket.send_text("ok")

    @rest(dependencies=[Depends(outer, use_cache=False)])
    class OuterService:
        inner: InnerService = Depends()

    class Catalog(Facade):
        outer: OuterService

    api = Rest()
    api.include(Module(Catalog))
    path = "/api/catalog/v0/outer/inner/chat"
    with TestClient(api.asgi(Boot(api))) as client:
        for headers in ({}, {"outer": "ok"}):
            with pytest.raises(WebSocketDisconnect) as error:
                with client.websocket_connect(path, headers=headers):
                    pass
            assert error.value.code == 1008
        with client.websocket_connect(
            path, headers={"outer": "ok", "inner": "ok"}
        ) as socket:
            assert socket.receive_text() == "ok"

    assert calls == ["outer", "outer", "inner", "outer", "inner", "action"]
