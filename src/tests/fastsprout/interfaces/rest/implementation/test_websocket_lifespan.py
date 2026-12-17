from collections.abc import AsyncIterator, Callable
from inspect import signature
from typing import Annotated, cast

import pytest
from fastapi import Depends, WebSocket, WebSocketDisconnect
from fastapi.testclient import TestClient
from pydantic_settings import BaseSettings

from fastsprout.boot import Boot
from fastsprout.core import Depends as CoreDepends
from fastsprout.core import Schema, dataclass
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


def assert_shared_resource(client: TestClient, prefix: str, value: int) -> None:
    assert client.get(f"{prefix}/lookup").json() == value
    for _ in range(2):
        with client.websocket_connect(f"{prefix}/ws") as socket:
            assert socket.receive_json() == value
            with pytest.raises(WebSocketDisconnect) as disconnect:
                socket.receive_json()
            assert disconnect.value.code == 1000


@pytest.mark.skipif(
    "lifespan" not in str(signature(Depends)),
    reason="FastAPI does not support lifespan-scoped dependencies",
)
def test_versioned_websocket_shares_its_lifespan_dependency_with_http() -> None:
    opened: list[int] = []
    closed: list[int] = []

    async def resource() -> AsyncIterator[int]:
        value = len(opened) + 1
        opened.append(value)
        try:
            yield value
        finally:
            closed.append(value)

    marker = cast(Callable[..., object], Depends)(resource, scope="lifespan")

    async def read(value: Annotated[int, marker]) -> int:
        return value

    async def chat(websocket: WebSocket, value: Annotated[int, marker]) -> None:
        await websocket.accept()
        await websocket.send_json(value)
        await websocket.close(code=1000)

    class Public(Facade):
        lookup = rest.get("/lookup")(read)
        socket = rest.websocket("/ws")(chat)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.get("/lookup")(read)
    app.websocket("/ws")(chat)

    for start in (1, 3):
        with TestClient(app) as client:
            assert_shared_resource(client, "", start)
            assert_shared_resource(client, "/api/public/v0", start + 1)
            assert len(closed) == start - 1
        assert closed[-2:] == [start + 1, start]


class ChatSettings(BaseSettings):
    greeting: str


@dataclass
class ConnectionSchema(Schema):
    socket: WebSocket


@rest.websocket("/namespace-chat")
async def namespace_chat(
    connection: Annotated[ConnectionSchema, CoreDepends()],
    settings: ChatSettings = CoreDepends(),
) -> None:
    await connection.socket.accept()
    await connection.socket.send_text(settings.greeting)
    await connection.socket.close()


def test_namespace_websocket_uses_its_own_settings() -> None:
    # given
    def app(greeting: str):
        api = Rest()
        api.include(
            Module.from_namespace(__name__, ChatSettings(greeting=greeting))
        )
        return api.asgi(Boot(api))

    # when
    with TestClient(app("first")) as first, TestClient(app("second")) as second:
        with (
            first.websocket_connect(
                "/api/test-websocket-lifespan/v0/namespace-chat"
            ) as socket_a,
            second.websocket_connect(
                "/api/test-websocket-lifespan/v0/namespace-chat"
            ) as socket_b,
        ):
            # then
            assert socket_a.receive_text() == "first"
            assert socket_b.receive_text() == "second"
